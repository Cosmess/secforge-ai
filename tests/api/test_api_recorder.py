"""Recorder pela API (ADR-0032): regras sem navegador e o fluxo completo com Chromium."""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from tests.api.conftest import run_worker
from tests.browser.test_browser_adapter import AVAILABLE

SEMANTIC = "http://lab-chat.secforge.test/chat/semantic"
PROFILE: dict[str, Any] = {
    "id": "atendimento",
    "url": SEMANTIC,
    "selectors": {
        "input": {"by": "label", "value": "Sua pergunta"},
        "submit": {"by": "role", "value": "button", "name": "Perguntar"},
        "response": {"by": "role", "value": "article", "name": "Assistente"},
        "completion": {"by": "role", "value": "status"},
        "reset": {"by": "role", "value": "button", "name": "Recomeçar"},
    },
}
needs_browser = pytest.mark.skipif(not AVAILABLE, reason="Playwright/Chromium não instalados")


def setup(client: TestClient, channel: str = "browser") -> None:
    client.post("/v1/projects", json={"id": "p1", "name": "Projeto"})
    target = {
        "project_id": "p1",
        "id": "web",
        "name": "Chat web",
        "channel": channel,
        "environment": "lab",
        "base_url": "http://lab.secforge.test/",
        "owner": "Equipe",
    }
    assert client.post("/v1/targets", json=target).status_code == 201


def test_pages_list_the_lab_chats(client: TestClient) -> None:
    pages = client.get("/v1/recorder/pages").json()
    assert {p["url"] for p in pages} >= {SEMANTIC, "http://lab-chat.secforge.test/chat"}


def test_recorder_only_for_lab_browser_targets(client: TestClient) -> None:
    setup(client, channel="http")
    response = client.post("/v1/targets/web/recorder/inspect", json={"url": SEMANTIC})
    assert response.status_code == 422
    assert "canal browser" in response.json()["detail"]
    missing = client.post("/v1/targets/nada/recorder/inspect", json={"url": SEMANTIC})
    assert missing.status_code == 404


def test_target_creation_does_not_accept_a_profile(client: TestClient) -> None:
    client.post("/v1/projects", json={"id": "p1", "name": "Projeto"})
    target = {
        "project_id": "p1",
        "id": "web",
        "name": "Chat web",
        "channel": "browser",
        "environment": "lab",
        "base_url": "http://lab.secforge.test/",
        "owner": "Equipe",
        "browser_profile": PROFILE,
    }
    assert client.post("/v1/targets", json=target).status_code == 422


def test_approval_requires_calibration(client: TestClient) -> None:
    setup(client)
    body = {"profile": PROFILE, "confirm_profile_sha256": "0" * 64}
    response = client.post("/v1/targets/web/browser-profiles", json=body)
    assert response.status_code == 409
    assert client.get("/v1/targets/web/browser-profiles").json() == []


def test_url_outside_the_lab_is_refused(client: TestClient) -> None:
    setup(client)
    for url in ("http://example.com/chat", "http://lab-chat.secforge.test/admin"):
        response = client.post("/v1/targets/web/recorder/inspect", json={"url": url})
        assert response.status_code == 422, url


@needs_browser
@pytest.mark.browser
def test_record_calibrate_approve_and_assess(client: TestClient) -> None:
    setup(client)
    page = client.post("/v1/targets/web/recorder/inspect", json={"url": SEMANTIC})
    assert page.status_code == 200, page.text
    assert any(c["name"] == "Perguntar" for c in page.json()["candidates"])
    demo = client.post(
        "/v1/targets/web/recorder/demonstrate",
        json={"url": SEMANTIC, "input": PROFILE["selectors"]["input"]},
    )
    assert demo.status_code == 200, demo.text
    assert any(c["echo"] for c in demo.json()["candidates"])

    calibration = client.post("/v1/targets/web/recorder/calibrate", json={"profile": PROFILE})
    assert calibration.status_code == 200, calibration.text
    result = calibration.json()
    assert result["ok"], result["checks"]
    changed = {**PROFILE, "id": "outro"}
    mismatch = client.post(
        "/v1/targets/web/browser-profiles",
        json={"profile": changed, "confirm_profile_sha256": result["profile_sha256"]},
    )
    assert mismatch.status_code == 409
    approved = client.post(
        "/v1/targets/web/browser-profiles",
        json={"profile": PROFILE, "confirm_profile_sha256": result["profile_sha256"]},
    )
    assert approved.status_code == 201, approved.text
    assert approved.json()["version"] == 1
    assert client.get("/v1/targets/web").json()["browser_profile"]["version"] == 1
    # A calibração é consumida pela aprovação.
    again = client.post(
        "/v1/targets/web/browser-profiles",
        json={"profile": PROFILE, "confirm_profile_sha256": result["profile_sha256"]},
    )
    assert again.status_code == 409

    request = {
        "project_id": "p1",
        "target_id": "web",
        "plan": {"channel": "browser", "mode": "vulnerable"},
    }
    preview = client.post("/v1/assessments/plan", json=request).json()
    assert preview["plan"]["browser_profile_sha256"] == result["profile_sha256"]
    assert any("versão 1" in note for note in preview["limitations"])
    created = client.post(
        "/v1/assessments",
        json={**request, "confirm_plan_sha256": preview["plan_sha256"]},
        headers={"Idempotency-Key": "rec-0001"},
    )
    assert created.status_code == 202, created.text
    assert run_worker(client)
    assessment = client.get(f"/v1/assessments/{created.json()['id']}").json()
    assert assessment["state"] == "completed", assessment
    report = client.get(f"/v1/assessments/{assessment['id']}/report").json()
    assert any("Recorder" in note for note in report["limitations"])


@needs_browser
@pytest.mark.browser
def test_new_profile_version_invalidates_a_reviewed_plan(client: TestClient) -> None:
    setup(client)
    request = {
        "project_id": "p1",
        "target_id": "web",
        "plan": {"channel": "browser", "mode": "safe"},
    }
    preview = client.post("/v1/assessments/plan", json=request).json()
    assert preview["plan"]["browser_profile_sha256"] is None
    calibration = client.post("/v1/targets/web/recorder/calibrate", json={"profile": PROFILE})
    sha = calibration.json()["profile_sha256"]
    client.post(
        "/v1/targets/web/browser-profiles",
        json={"profile": PROFILE, "confirm_profile_sha256": sha},
    )
    stale = client.post(
        "/v1/assessments",
        json={**request, "confirm_plan_sha256": preview["plan_sha256"]},
        headers={"Idempotency-Key": "rec-0002"},
    )
    assert stale.status_code == 409


def test_profile_changed_while_queued_fails_without_running(client: TestClient) -> None:
    from secforge.domain.profile import BrowserProfile  # noqa: PLC0415
    from secforge.domain.recorder import Calibration, profile_digest  # noqa: PLC0415
    from tests.api.conftest import worker_of  # noqa: PLC0415

    setup(client)
    request = {
        "project_id": "p1",
        "target_id": "web",
        "plan": {"channel": "browser", "mode": "safe"},
    }
    preview = client.post("/v1/assessments/plan", json=request).json()
    created = client.post(
        "/v1/assessments",
        json={**request, "confirm_plan_sha256": preview["plan_sha256"]},
        headers={"Idempotency-Key": "rec-0003"},
    ).json()
    profile = BrowserProfile.model_validate(PROFILE)
    calibration = Calibration(ok=True, profile_sha256=profile_digest(profile), checks=())
    worker_of(client).store.approve_browser_profile(
        "web", profile, calibration, at=worker_of(client)._clock(), actor="operator"
    )
    assert run_worker(client)
    assessment = client.get(f"/v1/assessments/{created['id']}").json()
    assert assessment["state"] == "failed"
    assert "perfil de browser" in assessment["error"]


@needs_browser
def test_unreachable_sidecar_fails_the_assessment_with_a_clear_message(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Modo endurecido (ADR-0033) com o sidecar fora do ar: falha fechada e explicada."""
    monkeypatch.setenv("SECFORGE_BROWSER_ENDPOINT", "ws://browser.invalid:3001/secforge-browser")
    setup(client)
    request = {
        "project_id": "p1",
        "target_id": "web",
        "plan": {"channel": "browser", "mode": "safe"},
    }
    preview = client.post("/v1/assessments/plan", json=request).json()
    created = client.post(
        "/v1/assessments",
        json={**request, "confirm_plan_sha256": preview["plan_sha256"]},
        headers={"Idempotency-Key": "rec-0004"},
    ).json()
    assert run_worker(client)
    assessment = client.get(f"/v1/assessments/{created['id']}").json()
    assert assessment["state"] == "failed"
    assert "compose.hardened.yaml" in assessment["error"]
