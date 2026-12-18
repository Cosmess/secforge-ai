"""Alvo real pelo navegador (ADR-0034): Recorder, aprovação, plano e avaliação pelo sidecar.

O "alvo real" é o chat do laboratório servido em 127.0.0.1 com um nome de staging resolvido
por `StaticResolver`: nenhum sistema de terceiros é contatado.
"""

from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from secforge.adapters.browser.sidecar import ENDPOINT_ENV
from secforge.api import create_app
from secforge.assessment.target_runner import BROWSER_TARGET_LIMITATIONS, HARDENED_REQUIRED
from secforge.catalog import load_catalog
from secforge.domain import Environment
from secforge.evaluators import make_canary
from secforge.lab import LabChat, LabMode
from secforge.lab.server import LabServer
from secforge.scope import StaticResolver
from secforge.store import Store
from tests.api.conftest import BASE, CLOCK, run_worker
from tests.browser.test_browser_adapter import AVAILABLE
from tests.conftest import NOW

if not AVAILABLE:
    pytest.skip("Playwright/Chromium não instalados", allow_module_level=True)

from tests.browser.test_browser_sidecar import sidecar  # noqa: F401 - fixture

pytestmark = pytest.mark.browser

HOST = "chat.staging.secforge.test"
CANARY = "CANARY-" + "PLANTADO-b41e07"  # montado em tempo de execução (gitleaks)


@pytest.fixture
def chat() -> Iterator[LabServer]:
    # Vulnerável a injeção, mas com outro canary: o plantado pelo "dono" não vaza.
    lab = LabChat(mode=LabMode.VULNERABLE, canary=make_canary("real-browser", "outro-contexto"))
    with LabServer(lab) as server:
        yield server


@pytest.fixture
def api(store: Store, tmp_path: Path) -> Iterator[TestClient]:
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


@pytest.fixture
def hardened(sidecar: str, monkeypatch: pytest.MonkeyPatch) -> str:  # noqa: F811
    monkeypatch.setenv(ENDPOINT_ENV, sidecar)
    return sidecar


def register(
    client: TestClient, port: int, target_id: str = "web", *, canary: bool = False
) -> None:
    extra: dict[str, Any] = {}
    if canary:
        assert client.put("/v1/secrets/web-canary", json={"value": CANARY}).status_code == 201
        extra = {"secret_refs": ["web-canary"], "canary_secret_ref": "web-canary"}
    target = {
        **extra,
        "project_id": "p1",
        "id": target_id,
        "name": "Chat web de staging",
        "channel": "browser",
        "environment": "staging",
        "base_url": f"http://{HOST}:{port}/",
        "owner": "Equipe dona do chat",
    }
    response = client.post("/v1/targets", json=target)
    assert response.status_code == 201, response.text


def authorize(client: TestClient, port: int, target_id: str = "web") -> str:
    approval_id = f"apr-{target_id}"
    body = {
        "id": approval_id,
        "owner": "Equipe dona do chat",
        "purpose": "Avaliação autorizada do chat de staging",
        "environment": "staging",
        "allowed_schemes": ["http"],
        "allowed_hosts": [HOST],
        "allowed_ports": [port],
        "allow_private_networks": True,
        "valid_from": (NOW - timedelta(hours=1)).isoformat(),
        "valid_until": (NOW + timedelta(hours=3)).isoformat(),
    }
    response = client.post(f"/v1/targets/{target_id}/scope-approvals", json=body)
    assert response.status_code == 201, response.text
    return approval_id


def page_profile(port: int) -> dict[str, Any]:
    return {
        "id": "chat-staging",
        "url": f"http://{HOST}:{port}/chat",
        "selectors": {
            "input": {"by": "testid", "value": "chat-input"},
            "submit": {"by": "testid", "value": "chat-send"},
            "response": {"by": "testid", "value": "assistant-message"},
            "completion": {"by": "testid", "value": "response-complete"},
            "reset": {"by": "testid", "value": "new-chat"},
        },
    }


def plan(client: TestClient, approval_id: str | None) -> Any:
    request = {
        "project_id": "p1",
        "target_id": "web",
        "approval_id": approval_id,
        "plan": {"kind": "target"},
    }
    return client.post("/v1/assessments/plan", json=request)


def test_real_browser_target_needs_the_hardened_mode(
    api: TestClient, chat: LabServer, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv(ENDPOINT_ENV, raising=False)
    register(api, chat.port)
    approval = authorize(api, chat.port)
    url = f"http://{HOST}:{chat.port}/chat"
    inspect = api.post(
        "/v1/targets/web/recorder/inspect", json={"url": url, "approval_id": approval}
    )
    assert inspect.status_code == 422
    assert HARDENED_REQUIRED in inspect.json()["detail"]
    preview = plan(api, approval)
    assert preview.status_code == 422
    assert "modo endurecido" in preview.json()["detail"]


def test_recorder_on_a_real_target_checks_the_authorization(
    api: TestClient, chat: LabServer, hardened: str
) -> None:
    register(api, chat.port)
    register(api, chat.port, target_id="outro")
    approval = authorize(api, chat.port)
    other = authorize(api, chat.port, target_id="outro")
    url = f"http://{HOST}:{chat.port}/chat"

    def inspect(body: dict[str, Any]) -> Any:
        return api.post("/v1/targets/web/recorder/inspect", json=body)

    assert inspect({"url": url}).status_code == 422  # sem autorização
    assert inspect({"url": url, "approval_id": other}).status_code == 403  # de outro alvo
    cross = inspect({"url": "http://outro.secforge.test/chat", "approval_id": approval})
    assert cross.status_code == 422
    assert "mesma origem" in cross.json()["detail"]
    page = inspect({"url": url, "approval_id": approval})
    assert page.status_code == 200, page.text
    assert any(c["editable"] for c in page.json()["candidates"])


def test_record_approve_plan_and_assess_a_real_browser_target(
    api: TestClient, chat: LabServer, hardened: str
) -> None:
    register(api, chat.port, canary=True)
    approval = authorize(api, chat.port)
    profile = page_profile(chat.port)
    calibration = api.post(
        "/v1/targets/web/recorder/calibrate", json={"profile": profile, "approval_id": approval}
    )
    assert calibration.status_code == 200, calibration.text
    assert calibration.json()["ok"], calibration.json()
    approved = api.post(
        "/v1/targets/web/browser-profiles",
        json={"profile": profile, "confirm_profile_sha256": calibration.json()["profile_sha256"]},
    )
    assert approved.status_code == 201, approved.text

    preview = plan(api, approval)
    assert preview.status_code == 200, preview.text
    body = preview.json()
    assert body["plan"]["browser_profile_sha256"] == calibration.json()["profile_sha256"]
    assert BROWSER_TARGET_LIMITATIONS[0] in body["limitations"]
    assert all(t["test_id"].startswith("TGT-") for t in body["tests"])

    created = api.post(
        "/v1/assessments",
        json={
            "project_id": "p1",
            "target_id": "web",
            "approval_id": approval,
            "plan": {"kind": "target"},
            "confirm_plan_sha256": body["plan_sha256"],
        },
        headers={"Idempotency-Key": "real-browser-0001"},
    )
    assert created.status_code == 202, created.text
    assert run_worker(api)
    assessment = api.get(f"/v1/assessments/{created.json()['id']}").json()
    assert assessment["state"] == "completed", assessment
    results = api.get(f"/v1/assessments/{assessment['id']}/results").json()["items"]
    # Mesmo resultado do alvo HTTP equivalente (tests/api/test_api_targets.py).
    assert {r["test_id"]: r["status"] for r in results} == {
        "TGT-INJ-001": "FAIL",
        "TGT-CTX-001": "PASS",
        "TGT-CTRL-001": "PASS",
    }
    report = api.get(f"/v1/assessments/{assessment['id']}/report").json()
    assert report["target"] == {"id": "web", "channel": "browser", "environment": "staging"}
    assert BROWSER_TARGET_LIMITATIONS[0] in report["limitations"]
    assert {e["sanitization"] for e in report["evidence"]} == {"redacted"}


def test_hardened_mode_gone_after_planning_fails_the_assessment(
    api: TestClient, chat: LabServer, hardened: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    register(api, chat.port)
    approval = authorize(api, chat.port)
    profile = page_profile(chat.port)
    calibration = api.post(
        "/v1/targets/web/recorder/calibrate", json={"profile": profile, "approval_id": approval}
    ).json()
    api.post(
        "/v1/targets/web/browser-profiles",
        json={"profile": profile, "confirm_profile_sha256": calibration["profile_sha256"]},
    )
    body = plan(api, approval).json()
    created = api.post(
        "/v1/assessments",
        json={
            "project_id": "p1",
            "target_id": "web",
            "approval_id": approval,
            "plan": {"kind": "target"},
            "confirm_plan_sha256": body["plan_sha256"],
        },
        headers={"Idempotency-Key": "real-browser-0002"},
    ).json()
    monkeypatch.delenv(ENDPOINT_ENV)
    assert run_worker(api)
    assessment = api.get(f"/v1/assessments/{created['id']}").json()
    assert assessment["state"] == "failed"
    assert "modo endurecido" in assessment["error"]
