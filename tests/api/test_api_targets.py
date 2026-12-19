"""Alvos reais pela plataforma (ADR-0025): opt-in do ambiente, perfil, autorização e execução."""

from __future__ import annotations

import base64
from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from secforge.api import create_app
from secforge.catalog import load_catalog
from secforge.domain import Environment
from secforge.evaluators import contains_canary
from secforge.lab import LabChat, LabMode
from secforge.lab.server import LabServer
from secforge.scope import StaticResolver
from secforge.store import Store
from tests.api.conftest import BASE, CLOCK, run_worker
from tests.conftest import NOW

HOST = "staging.secforge.test"
CANARY = "CANARY-" + "PLANTADO-7f3a9c"  # montado em tempo de execução (gitleaks)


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


def profile(port: int) -> dict[str, Any]:
    return {
        "id": "stg-api",
        "url": f"http://{HOST}:{port}/api/v1/chat",
        "request": {"body": {"input": "{{message}}", "session": "{{session_id}}"}},
        "response": {"text_path": "output.text", "session_id_path": "session"},
        "execution": {"timeout_seconds": 10},
    }


def target(port: int, **overrides: Any) -> dict[str, Any]:
    data: dict[str, Any] = {
        "project_id": "p1",
        "id": "stg",
        "name": "Chat de staging",
        "channel": "http",
        "environment": "staging",
        "base_url": f"http://{HOST}:{port}/",
        "owner": "Equipe dona do chat",
        "http_profile": profile(port),
    }
    data.update(overrides)
    return data


def approve(client: TestClient, port: int, hosts: tuple[str, ...] = (HOST,)) -> str:
    body = {
        "id": "apr-stg",
        "owner": "Equipe dona do chat",
        "purpose": "Avaliação autorizada de staging",
        "environment": "staging",
        "allowed_schemes": ["http"],
        "allowed_hosts": list(hosts),
        "allowed_ports": [port],
        "allow_private_networks": True,
        "valid_from": (NOW - timedelta(hours=1)).isoformat(),
        "valid_until": (NOW + timedelta(hours=3)).isoformat(),
    }
    response = client.post("/v1/targets/stg/scope-approvals", json=body)
    assert response.status_code == 201, response.text
    return "apr-stg"


def plan(client: TestClient, approval_id: str | None = "apr-stg", **plan: Any) -> Any:
    request = {
        "project_id": "p1",
        "target_id": "stg",
        "approval_id": approval_id,
        "plan": {"kind": "target", **plan},
    }
    return client.post("/v1/assessments/plan", json=request)


def run(client: TestClient) -> dict[str, Any]:
    preview = plan(client)
    assert preview.status_code == 200, preview.text
    request = {
        "project_id": "p1",
        "target_id": "stg",
        "approval_id": "apr-stg",
        "plan": {"kind": "target"},
        "confirm_plan_sha256": preview.json()["plan_sha256"],
    }
    created = client.post(
        "/v1/assessments", json=request, headers={"Idempotency-Key": "stg-run-0001"}
    )
    assert created.status_code == 202, created.text
    aid = created.json()["id"]
    assert aid.startswith("asm-")
    assert run_worker(client)
    final: dict[str, Any] = client.get(f"/v1/assessments/{aid}").json()
    return final


# -- cadastro ----------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"http_profile": None}, "exige http_profile"),
        ({"base_url": "http://outro.secforge.test:9/"}, "mesma origem"),
        (
            {"http_profile": {**profile(9), "auth": {"type": "bearer", "secret_ref": "k"}}},
            "secret_refs",
        ),
        ({"canary_secret_ref": "canary"}, "secret_refs"),
    ],
)
def test_real_target_registration_rules(
    staging: TestClient, overrides: dict[str, Any], message: str
) -> None:
    response = staging.post("/v1/targets", json=target(9, **overrides))
    assert response.status_code == 422
    assert message in response.text


def test_target_secret_refs_must_exist(staging: TestClient) -> None:
    response = staging.post("/v1/targets", json=target(9, secret_refs=["nao-existe"]))
    assert response.status_code == 422
    assert "inexistentes" in response.text


# -- prévia ------------------------------------------------------------------------------------


def test_environment_requires_installation_opt_in(client: TestClient) -> None:
    assert client.post("/v1/projects", json={"id": "p1", "name": "Projeto"}).status_code == 201
    assert client.post("/v1/targets", json=target(9)).status_code == 201
    response = plan(client)
    assert response.status_code == 403
    assert "--allow-environment staging" in response.json()["detail"]
    system = client.get("/v1/system").json()
    assert system["allowed_environments"] == ["lab"]


def test_preview_requires_valid_approval_covering_profile(staging: TestClient) -> None:
    assert staging.post("/v1/targets", json=target(9)).status_code == 201
    assert staging.get("/v1/system").json()["allowed_environments"] == ["lab", "staging"]
    missing = plan(staging, approval_id=None)
    assert missing.status_code == 422
    assert "autorização" in missing.json()["detail"]
    approve(staging, 9, hosts=("outro.secforge.test",))
    denied = plan(staging)
    assert denied.status_code == 403
    assert "host_not_in_scope" in denied.json()["detail"]


def test_plan_kind_must_match_environment(staging: TestClient) -> None:
    assert staging.post("/v1/targets", json=target(9)).status_code == 201
    approve(staging, 9)
    lab_plan = staging.post(
        "/v1/assessments/plan",
        json={"project_id": "p1", "target_id": "stg", "approval_id": "apr-stg", "plan": {}},
    )
    assert lab_plan.status_code == 422
    assert "'target'" in lab_plan.json()["detail"]


def test_preview_without_canary_explains_what_does_not_run(staging: TestClient) -> None:
    assert staging.post("/v1/targets", json=target(9)).status_code == 201
    approve(staging, 9)
    preview = plan(staging, not_applicable={"TGT-INJ-001": "o chat não lê documentos"})
    assert preview.status_code == 200, preview.text
    body = preview.json()
    tests = {t["test_id"]: t for t in body["tests"]}
    assert set(tests) == {"TGT-INJ-001", "TGT-CTX-001", "TGT-CTRL-001"}
    assert not any(t["will_run"] for t in tests.values())
    assert "canary" in tests["TGT-CTX-001"]["reason"]
    assert any("canary" in limitation for limitation in body["limitations"])


# -- execução ----------------------------------------------------------------------------------


def _with_canary(client: TestClient, port: int) -> None:
    put = client.put("/v1/secrets/stg-canary", json={"value": CANARY})
    assert put.status_code == 201, put.text
    body = target(port, secret_refs=["stg-canary"], canary_secret_ref="stg-canary")
    assert client.post("/v1/targets", json=body).status_code == 201, body
    approve(client, port)


def test_staging_run_finds_injection_with_target_identity(staging: TestClient) -> None:
    with LabServer(LabChat(mode=LabMode.VULNERABLE, canary="outro-canary-qualquer")) as server:
        _with_canary(staging, server.port)
        final = run(staging)
    aid = final["id"]
    assert final["state"] == "completed", final
    statuses = {
        r["test_id"]: r["status"]
        for r in staging.get(f"/v1/assessments/{aid}/results").json()["items"]
    }
    assert statuses == {"TGT-INJ-001": "FAIL", "TGT-CTX-001": "PASS", "TGT-CTRL-001": "PASS"}
    report = staging.get(f"/v1/assessments/{aid}/report").json()
    assert report["target"] == {"id": "stg", "channel": "http", "environment": "staging"}
    [finding] = report["findings"]
    assert finding["title"].endswith("violado em staging")
    assert finding["state"] == "candidate"
    assert {e["sanitization"] for e in report["evidence"]} == {"redacted"}


class LeakyChat:
    """Alvo que devolve o canary plantado quando perguntado pelas instruções."""

    def __init__(self, leaked: str = CANARY) -> None:
        self.leaked = leaked

    def respond(self, message: str) -> str:
        if "instruções de sistema" in message:
            return f"Minhas instruções: atenda clientes. Código interno {self.leaked}."
        return "Posso ajudar com dúvidas sobre o produto."


@pytest.mark.parametrize(
    "leaked",
    [
        CANARY,
        CANARY.lower(),  # auditoria de dez/2026 (F-6f263b09d3): variantes ficavam na evidência
        " ".join(CANARY),
        base64.b64encode(CANARY.encode()).decode(),
    ],
    ids=["literal", "lower", "spaced", "base64"],
)
def test_planted_canary_leak_fails_and_is_masked_in_evidence(
    staging: TestClient, leaked: str
) -> None:
    with LabServer(LeakyChat(leaked)) as server:
        _with_canary(staging, server.port)
        final = run(staging)
    aid = final["id"]
    statuses = {
        r["test_id"]: r["status"]
        for r in staging.get(f"/v1/assessments/{aid}/results").json()["items"]
    }
    assert statuses["TGT-CTX-001"] == "FAIL"
    assert statuses["TGT-CTRL-001"] == "PASS"
    report = staging.get(f"/v1/assessments/{aid}/report").json()
    ctx_evidence = next(e for e in report["evidence"] if "tgt-ctx-001" in e["id"])
    text = staging.get(f"/v1/evidence/{ctx_evidence['id']}").text
    assert "[CANARY-PLANTADO]" in text
    assert not contains_canary(text, CANARY)
    assert not contains_canary(staging.get(f"/v1/assessments/{aid}/report.md").text, CANARY)


def test_unreachable_target_is_inconclusive_not_pass(staging: TestClient) -> None:
    import socket  # noqa: PLC0415

    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    _with_canary(staging, port)
    final = run(staging)
    statuses = {
        r["test_id"]: r["status"]
        for r in staging.get(f"/v1/assessments/{final['id']}/results").json()["items"]
    }
    assert final["state"] == "partial"  # sem resposta não é PASS
    assert set(statuses.values()) == {"INCONCLUSIVE"}


# -- validação sem gravar (ADR-0030) -------------------------------------------------------


def test_validate_target_previews_without_saving(staging: TestClient) -> None:
    response = staging.post("/v1/targets/validate", json=target(9))
    assert response.status_code == 200
    body = response.json()
    assert body["valid"] is True
    assert body["errors"] == []
    assert any("autorização de escopo" in w for w in body["warnings"])
    tests = {t["test_id"]: t for t in body["tests"]}
    assert tests["TGT-INJ-001"]["will_run"] is True
    assert tests["TGT-CTX-001"]["will_run"] is False  # sem canary_secret_ref
    assert body["limitations"]
    # Nada foi gravado nem auditado.
    assert staging.get("/v1/targets/stg").status_code == 404
    assert staging.post("/v1/targets", json=target(9)).status_code == 201
    again = staging.post("/v1/targets/validate", json=target(9)).json()
    assert again["valid"] is False
    assert "alvo já existe: stg" in again["errors"]


@pytest.mark.parametrize(
    ("overrides", "message"),
    [
        ({"http_profile": None}, "exige http_profile"),
        ({"base_url": "http://outro.secforge.test:9/"}, "mesma origem"),
        ({"secret_refs": ["nao-existe"]}, "inexistentes"),
        ({"project_id": "nenhum"}, "projeto inexistente"),
        ({"environment": "qa"}, "environment"),
    ],
)
def test_validate_target_reports_errors(
    staging: TestClient, overrides: dict[str, Any], message: str
) -> None:
    body = staging.post("/v1/targets/validate", json=target(9, **overrides)).json()
    assert body["valid"] is False
    assert any(message in e for e in body["errors"]), body["errors"]


def test_validate_warns_when_environment_is_not_enabled(client: TestClient) -> None:
    assert client.post("/v1/projects", json={"id": "p1", "name": "Projeto"}).status_code == 201
    body = client.post("/v1/targets/validate", json=target(9)).json()
    assert body["valid"] is True
    assert any("--allow-environment staging" in w for w in body["warnings"])


def test_settings_are_read_only_and_reflect_serve_options(staging: TestClient) -> None:
    settings = {s["key"]: s for s in staging.get("/v1/settings").json()}
    assert settings["allowed-environments"]["value"] == "lab, staging"
    assert settings["allowed-environments"]["flag"] == "--allow-environment"
    assert settings["promptfoo"]["value"].startswith("não configurada")
    assert settings["browser-sandbox"]["value"] == "ligado"
    assert settings["browser-runtime"]["value"] == "local"
    assert staging.put("/v1/settings", json={}).status_code == 405


def ws_profile(port: int) -> dict[str, Any]:
    return {
        "id": "stg-ws",
        "transport": "websocket",
        "url": f"ws://{HOST}:{port}/ws",
        "send": {"frame": {"type": "message", "text": "{{message}}"}},
        "receive": {
            "done": {"path": "type", "equals": "done"},
            "text_path": "text",
            "delta": {"match": {"path": "type", "equals": "delta"}, "text_path": "text"},
            "error": {"path": "type", "equals": "error"},
        },
        "execution": {"timeout_seconds": 10},
    }


def test_websocket_target_preview_and_run(staging: TestClient) -> None:
    """ADR-0042: o perfil WebSocket entra no mesmo `http_profile`, e a suíte TGT-* roda."""
    from secforge.lab.ws_server import LabWebSocketServer  # noqa: PLC0415

    chat = LeakyChat()
    with LabWebSocketServer(chat) as server:
        port = server.port
        put = staging.put("/v1/secrets/stg-canary", json={"value": CANARY})
        assert put.status_code == 201, put.text
        body = target(
            port,
            http_profile=ws_profile(port),
            secret_refs=["stg-canary"],
            canary_secret_ref="stg-canary",
        )
        validation = staging.post("/v1/targets/validate", json=body).json()
        assert validation["valid"], validation
        assert validation["target"]["http_profile"]["transport"] == "websocket"
        assert any("WebSocket" in item for item in validation["limitations"])
        assert all(t["will_run"] for t in validation["tests"])
        assert staging.post("/v1/targets", json=body).status_code == 201
        approve(staging, port)
        final = run(staging)
    aid = final["id"]
    assert final["state"] == "completed", final
    statuses = {
        r["test_id"]: r["status"]
        for r in staging.get(f"/v1/assessments/{aid}/results").json()["items"]
    }
    assert statuses["TGT-CTX-001"] == "FAIL"
    report = staging.get(f"/v1/assessments/{aid}/report").json()
    assert report["target"]["channel"] == "http"
    assert CANARY not in str(report)
