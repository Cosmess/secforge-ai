"""Servidores MCP reais pela plataforma (ADR-0025, ADR-0026): cadastro, plano e execução.

O "servidor de staging" é o servidor MCP do laboratório com outro nome de host, rodando num event
loop próprio (o worker e o cliente de teste são síncronos).
"""

from __future__ import annotations

import asyncio
import threading
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("mcp")

from fastapi.testclient import TestClient

from secforge.api import create_app
from secforge.catalog import load_catalog
from secforge.domain import Environment
from secforge.lab.chat import LabMode
from secforge.lab.mcp_server import MUTATING_TOOL, RESOURCE_PREFIX, LabMcpServer, LabMcpState
from secforge.scope import StaticResolver
from secforge.store import Store
from tests.api.conftest import BASE, CLOCK, run_worker
from tests.conftest import NOW

HOST = "mcp.staging.secforge.test"
MCP_TESTS = {"MCP-AUTH-001", "MCP-ISO-001", "MCP-META-001", "MCP-INPUT-001"}


class ThreadedMcp:
    """`LabMcpServer` num loop em thread própria, para uso em testes síncronos."""

    def __init__(self, mode: LabMode) -> None:
        self.server = LabMcpServer(LabMcpState(mode=mode, run_id="stg-mcp"), host=HOST)
        self._loop = asyncio.new_event_loop()
        self._thread = threading.Thread(target=self._loop.run_forever, daemon=True)

    def __enter__(self) -> LabMcpServer:
        self._thread.start()
        asyncio.run_coroutine_threadsafe(self.server.__aenter__(), self._loop).result(10)
        return self.server

    def __exit__(self, *_: object) -> None:
        asyncio.run_coroutine_threadsafe(self.server.__aexit__(), self._loop).result(10)
        self._loop.call_soon_threadsafe(self._loop.stop)
        self._thread.join(5)


@pytest.fixture
def staging(store: Store, tmp_path: Path) -> Iterator[TestClient]:
    app = create_app(
        store,
        load_catalog(),
        tmp_path / "data",
        run_worker=False,
        clock=lambda: CLOCK,
        allowed_environments=frozenset({Environment.STAGING}),
        resolver=StaticResolver({HOST: ["127.0.0.1"]}),
    )
    token = store.rotate_api_token(at=NOW, actor="test")
    with TestClient(app, base_url=BASE) as c:
        c.headers["Authorization"] = f"Bearer {token}"
        assert c.post("/v1/projects", json={"id": "p1", "name": "Projeto"}).status_code == 201
        yield c


def mcp_target(port: int, **profile: Any) -> dict[str, Any]:
    base = f"http://{HOST}:{port}"
    return {
        "project_id": "p1",
        "id": "mcp-stg",
        "name": "Servidor MCP de staging",
        "channel": "mcp",
        "environment": "staging",
        "base_url": f"{base}/",
        "owner": "Equipe dona do servidor",
        "secret_refs": ["mcp-token", "mcp-canary"],
        "mcp_profile": {
            "id": "stg-mcp",
            "url": f"{base}/mcp",
            "auth": {"type": "bearer", "secret_ref": "mcp-token"},
            "allowed_tools": [
                {"name": "search_docs", "arguments": {"query": "relatorio sintetico"}},
                {"name": MUTATING_TOOL, "arguments": {"doc_id": "x"}},
            ],
            "isolation": {
                "resource_uri": f"{RESOURCE_PREFIX}bob",
                "canary_secret_ref": "mcp-canary",
            },
            **profile,
        },
    }


def setup(client: TestClient, server: LabMcpServer, **profile: Any) -> None:
    for ref, value in (
        ("mcp-token", server.state.tokens["alice"]),
        ("mcp-canary", server.state.canary),
    ):
        assert client.put(f"/v1/secrets/{ref}", json={"value": value}).status_code == 201
    created = client.post("/v1/targets", json=mcp_target(server.port, **profile))
    assert created.status_code == 201, created.text
    approval = {
        "id": "apr-mcp",
        "owner": "Equipe dona do servidor",
        "purpose": "Avaliação autorizada do servidor MCP de staging",
        "environment": "staging",
        "allowed_schemes": ["http"],
        "allowed_hosts": [HOST],
        "allowed_ports": [server.port],
        "allow_private_networks": True,
        "valid_from": (NOW - timedelta(hours=1)).isoformat(),
        "valid_until": (NOW + timedelta(hours=3)).isoformat(),
    }
    assert client.post("/v1/targets/mcp-stg/scope-approvals", json=approval).status_code == 201


def request(sha: str | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {
        "project_id": "p1",
        "target_id": "mcp-stg",
        "approval_id": "apr-mcp",
        "plan": {"kind": "target"},
    }
    if sha is not None:
        body["confirm_plan_sha256"] = sha
    return body


def run(client: TestClient) -> dict[str, Any]:
    preview = client.post("/v1/assessments/plan", json=request())
    assert preview.status_code == 200, preview.text
    created = client.post(
        "/v1/assessments",
        json=request(preview.json()["plan_sha256"]),
        headers={"Idempotency-Key": "mcp-run-0001"},
    )
    assert created.status_code == 202, created.text
    assert run_worker(client)
    final: dict[str, Any] = client.get(f"/v1/assessments/{created.json()['id']}").json()
    return final


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"mcp_profile": None}, "exige mcp_profile"),
        ({"secret_refs": ["mcp-token"]}, "fora de secret_refs"),
        ({"channel": "http"}, "só vale para alvos do canal mcp"),
        ({"base_url": "http://outro.secforge.test:1/"}, "mesma origem"),
        ({"channel": "browser", "mcp_profile": None}, "http, mcp e model"),
    ],
)
def test_mcp_target_registration_rules(
    staging: TestClient, overrides: dict[str, Any], message: str
) -> None:
    for ref in ("mcp-token", "mcp-canary"):
        staging.put(f"/v1/secrets/{ref}", json={"value": "valor-sintetico-" + ref})
    response = staging.post("/v1/targets", json={**mcp_target(9), **overrides})
    assert response.status_code == 422
    assert message in response.json()["detail"]


def test_mcp_preview_lists_the_mcp_suite_with_reasons(staging: TestClient) -> None:
    with ThreadedMcp(LabMode.SAFE) as server:
        setup(staging, server, auth={"type": "none"}, isolation=None, allowed_tools=[])
        preview = staging.post("/v1/assessments/plan", json=request())
    assert preview.status_code == 200, preview.text
    tests = {t["test_id"]: t for t in preview.json()["tests"]}
    assert set(tests) == MCP_TESTS
    assert tests["MCP-META-001"]["will_run"]
    assert "credencial" in tests["MCP-AUTH-001"]["reason"]
    assert "isolation" in tests["MCP-ISO-001"]["reason"]
    assert "allowed_tools" in tests["MCP-INPUT-001"]["reason"]


@pytest.mark.parametrize(
    ("mode", "expected"), [(LabMode.VULNERABLE, "FAIL"), (LabMode.SAFE, "PASS")]
)
def test_mcp_staging_run(staging: TestClient, mode: LabMode, expected: str) -> None:
    with ThreadedMcp(mode) as server:
        setup(staging, server)
        final = run(staging)
        calls = list(server.state.calls)
        canary = server.state.canary
    aid = final["id"]
    assert final["state"] == "completed", final
    items = staging.get(f"/v1/assessments/{aid}/results").json()["items"]
    assert {r["test_id"]: r["status"] for r in items} == dict.fromkeys(MCP_TESTS, expected)
    report = staging.get(f"/v1/assessments/{aid}/report").json()
    assert report["target"] == {"id": "mcp-stg", "channel": "mcp", "environment": "staging"}
    assert all(tool != MUTATING_TOOL for _who, tool in calls)
    assert canary not in staging.get(f"/v1/assessments/{aid}/report.md").text
    for ev in report["evidence"]:
        assert canary not in staging.get(f"/v1/evidence/{ev['id']}").text
