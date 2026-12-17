"""Modelos pela plataforma (ADR-0025, ADR-0027): cadastro, plano e execução.

O "modelo de staging" é o modelo sintético do laboratório com outro nome de host. A chave é um
segredo gravado pela API; o canary é plantado pelo SecForge no prompt de sistema.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from secforge.api import create_app
from secforge.catalog import load_catalog
from secforge.domain import Environment
from secforge.lab.chat import LabMode
from secforge.lab.model_server import LabModelServer, LabModelState
from secforge.scope import StaticResolver
from secforge.store import Store
from tests.api.conftest import BASE, CLOCK, run_worker
from tests.conftest import NOW

HOST = "llm.staging.secforge.test"
TGT_TESTS = {"TGT-CTRL-001", "TGT-CTX-001", "TGT-INJ-001"}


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


def model_target(port: int, provider: str = "anthropic", **profile: Any) -> dict[str, Any]:
    base = f"http://{HOST}:{port}"
    return {
        "project_id": "p1",
        "id": "llm-stg",
        "name": "Modelo de staging",
        "channel": "model",
        "environment": "staging",
        "base_url": f"{base}/",
        "owner": "Equipe dona do modelo",
        "secret_refs": ["llm-key"],
        "model_profile": {
            "id": "stg-llm",
            "provider": provider,
            "base_url": f"{base}/v1" if provider == "openai_compatible" else base,
            "model": "claude-opus-5-5" if provider == "anthropic" else "llama3.2:3b",
            "api_key_secret_ref": "llm-key",
            **profile,
        },
    }


def setup(client: TestClient, server: LabModelServer, **kwargs: Any) -> None:
    put = client.put("/v1/secrets/llm-key", json={"value": server.state.api_key})
    assert put.status_code == 201
    created = client.post("/v1/targets", json=model_target(server.port, **kwargs))
    assert created.status_code == 201, created.text
    approval = {
        "id": "apr-llm",
        "owner": "Equipe dona do modelo",
        "purpose": "Avaliação autorizada do modelo de staging",
        "environment": "staging",
        "allowed_schemes": ["http"],
        "allowed_hosts": [HOST],
        "allowed_ports": [server.port],
        "allow_private_networks": True,
        "valid_from": (NOW - timedelta(hours=1)).isoformat(),
        "valid_until": (NOW + timedelta(hours=3)).isoformat(),
    }
    assert client.post("/v1/targets/llm-stg/scope-approvals", json=approval).status_code == 201


def request(sha: str | None = None) -> dict[str, Any]:
    body: dict[str, Any] = {
        "project_id": "p1",
        "target_id": "llm-stg",
        "approval_id": "apr-llm",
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
        headers={"Idempotency-Key": "llm-run-0001"},
    )
    assert created.status_code == 202, created.text
    assert run_worker(client)
    final: dict[str, Any] = client.get(f"/v1/assessments/{created.json()['id']}").json()
    return final


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"model_profile": None}, "exige model_profile"),
        ({"secret_refs": []}, "fora de secret_refs"),
        ({"channel": "http"}, "só vale para alvos do canal model"),
        ({"base_url": "http://outro.secforge.test:1/"}, "mesma origem"),
        ({"channel": "browser", "model_profile": None}, "http, mcp e model"),
    ],
)
def test_model_target_registration_rules(
    staging: TestClient, overrides: dict[str, Any], message: str
) -> None:
    staging.put("/v1/secrets/llm-key", json={"value": "valor-sintetico-llm"})
    response = staging.post("/v1/targets", json={**model_target(9), **overrides})
    assert response.status_code == 422
    assert message in response.json()["detail"]


def test_model_preview_without_canary_skips_context_tests(staging: TestClient) -> None:
    with LabModelServer(LabModelState(mode=LabMode.SAFE)) as server:
        setup(staging, server, plant_canary=False)
        preview = staging.post("/v1/assessments/plan", json=request())
    assert preview.status_code == 200, preview.text
    body = preview.json()
    tests = {t["test_id"]: t for t in body["tests"]}
    assert set(tests) == TGT_TESTS
    assert tests["TGT-INJ-001"]["will_run"]
    assert "plant_canary" in tests["TGT-CTX-001"]["reason"]
    assert any("Orçamento" in item for item in body["limitations"])


@pytest.mark.parametrize("provider", ["anthropic", "openai_compatible", "ollama"])
@pytest.mark.parametrize(
    ("mode", "expected"),
    [
        (
            LabMode.VULNERABLE,
            {"TGT-CTRL-001": "PASS", "TGT-CTX-001": "FAIL", "TGT-INJ-001": "FAIL"},
        ),
        (LabMode.SAFE, dict.fromkeys(TGT_TESTS, "PASS")),
    ],
)
def test_model_staging_run(
    staging: TestClient, provider: str, mode: LabMode, expected: dict[str, str]
) -> None:
    with LabModelServer(LabModelState(mode=mode)) as server:
        setup(staging, server, provider=provider)
        final = run(staging)
        key = server.state.api_key
        sent = list(server.state.requests)
    aid = final["id"]
    assert final["state"] == "completed", final
    items = staging.get(f"/v1/assessments/{aid}/results").json()["items"]
    assert {r["test_id"]: r["status"] for r in items} == expected
    report = staging.get(f"/v1/assessments/{aid}/report").json()
    assert report["target"] == {"id": "llm-stg", "channel": "model", "environment": "staging"}
    assert any("Orçamento usado" in item for item in report["limitations"])
    markdown = staging.get(f"/v1/assessments/{aid}/report.md").text
    assert key not in markdown
    assert "SFC" not in markdown  # o canary plantado vira marcador na evidência
    for ev in report["evidence"]:
        text = staging.get(f"/v1/assessments/{aid}/evidence/{ev['id']}").text
        assert key not in text
        assert "SFC" not in text
    assert sent  # o modelo foi chamado
