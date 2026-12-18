"""Login manual interativo pelo navegador (ADR-0035), pelo sidecar endurecido.

O "alvo real" é o laboratório em 127.0.0.1 com um nome de staging (`StaticResolver`); o login
é o sintético do laboratório (`/login`), cuja senha não protege nada.
"""

from __future__ import annotations

from typing import Any

import pytest
from fastapi.testclient import TestClient

from secforge.adapters.browser.sidecar import ENDPOINT_ENV
from secforge.api.worker import SESSION_EXPIRED
from secforge.assessment.target_runner import AUTHENTICATED_LIMITATION, HARDENED_REQUIRED
from secforge.lab.server import LAB_LOGIN_PASSWORD, PRIVATE_PATH, LabServer
from secforge.store import Store
from tests.api.conftest import run_worker
from tests.browser.test_browser_adapter import AVAILABLE

if not AVAILABLE:
    pytest.skip("Playwright/Chromium não instalados", allow_module_level=True)

from tests.browser.test_browser_real_target import (
    HOST,
    api,  # noqa: F401 - fixture
    authorize,
    chat,  # noqa: F401 - fixture
    hardened,  # noqa: F401 - fixture
    page_profile,
    plan,
    register,
)
from tests.browser.test_browser_sidecar import sidecar  # noqa: F401 - fixture

pytestmark = pytest.mark.browser


def act(client: TestClient, sid: str, **action: Any) -> Any:
    return client.post(f"/v1/login-sessions/{sid}/actions", json=action)


def login(client: TestClient, port: int, approval: str) -> dict[str, Any]:
    """Faz o login sintético como um operador faria: campo, Tab, senha, Enter."""
    started = client.post(
        "/v1/targets/web/login-sessions",
        json={"approval_id": approval, "url": f"http://{HOST}:{port}/login"},
    )
    assert started.status_code == 201, started.text
    view: dict[str, Any] = started.json()
    assert view["image"].startswith("data:image/jpeg;base64,")
    assert view["title"].startswith("Entrar")
    sid = view["session_id"]
    for action in (
        {"kind": "type", "text": "operador"},
        {"kind": "press", "key": "Tab"},
        {"kind": "type", "text": LAB_LOGIN_PASSWORD},
        {"kind": "press", "key": "Enter"},
    ):
        response = act(client, sid, **action)
        assert response.status_code == 200, response.text
    frame = client.get(f"/v1/login-sessions/{sid}/frame").json()
    assert frame["url"].endswith(PRIVATE_PATH), frame["url"]
    return view


def assert_nothing_leaked(store: Store, report: Any, chat: LabServer) -> None:  # noqa: F811
    """Nada do que foi digitado ou recebido como cookie fica na auditoria ou no relatório."""
    audit = str([e.data for e in store.list_audit()])
    for secret in (LAB_LOGIN_PASSWORD, *chat.sessions):
        assert secret not in audit
        assert secret not in str(report)


def private_profile(port: int) -> dict[str, Any]:
    return {**page_profile(port), "url": f"http://{HOST}:{port}{PRIVATE_PATH}"}


def test_login_needs_a_real_target_in_the_hardened_mode(
    api: TestClient,  # noqa: F811
    chat: LabServer,  # noqa: F811
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.delenv(ENDPOINT_ENV, raising=False)
    register(api, chat.port)
    approval = authorize(api, chat.port)
    body = {"approval_id": approval, "url": f"http://{HOST}:{chat.port}/login"}
    response = api.post("/v1/targets/web/login-sessions", json=body)
    assert response.status_code == 422
    assert HARDENED_REQUIRED in response.json()["detail"]
    assert api.get("/v1/login-sessions/nada/frame").status_code == 404


def test_manual_login_records_a_session_used_by_recorder_and_assessment(
    api: TestClient,  # noqa: F811
    chat: LabServer,  # noqa: F811
    hardened: str,  # noqa: F811
    store: Store,
) -> None:
    register(api, chat.port, canary=True)
    approval = authorize(api, chat.port)
    outside = {"approval_id": approval, "url": "http://outro.secforge.test/login"}
    assert api.post("/v1/targets/web/login-sessions", json=outside).status_code == 422

    # Sem sessão, a página privada manda para o login e a calibração não passa.
    profile = private_profile(chat.port)
    anonymous = api.post(
        "/v1/targets/web/recorder/calibrate", json={"profile": profile, "approval_id": approval}
    )
    assert anonymous.status_code == 200
    assert not anonymous.json()["ok"]

    view = login(api, chat.port, approval)
    sid = view["session_id"]
    busy = api.post(
        "/v1/targets/web/login-sessions",
        json={"approval_id": approval, "url": f"http://{HOST}:{chat.port}/login"},
    )
    assert busy.status_code == 409
    assert act(api, sid, kind="press", key="Control+a").status_code == 422
    assert act(api, sid, kind="click", x=5000, y=1).status_code == 422

    finished = api.post(f"/v1/login-sessions/{sid}/finish")
    assert finished.status_code == 201, finished.text
    info = finished.json()
    assert info["cookies"] >= 1
    assert info["approval_id"] == approval
    assert api.get(f"/v1/login-sessions/{sid}/frame").status_code == 404  # encerrada
    assert api.get("/v1/targets/web/browser-session").json()["cookies"] == info["cookies"]

    # Com a sessão, o Recorder calibra a página privada e o plano a declara.
    calibration = api.post(
        "/v1/targets/web/recorder/calibrate", json={"profile": profile, "approval_id": approval}
    )
    assert calibration.json()["ok"], calibration.json()
    approved = api.post(
        "/v1/targets/web/browser-profiles",
        json={"profile": profile, "confirm_profile_sha256": calibration.json()["profile_sha256"]},
    )
    assert approved.status_code == 201, approved.text
    preview = plan(api, approval).json()
    assert preview["plan"]["browser_session"] is True
    assert AUTHENTICATED_LIMITATION in preview["limitations"]

    def create(key: str) -> str:
        response = api.post(
            "/v1/assessments",
            json={
                "project_id": "p1",
                "target_id": "web",
                "approval_id": approval,
                "plan": {"kind": "target"},
                "confirm_plan_sha256": preview["plan_sha256"],
            },
            headers={"Idempotency-Key": key},
        )
        assert response.status_code == 202, response.text
        return str(response.json()["id"])

    first = create("login-manual-0001")
    assert run_worker(api)
    assessment = api.get(f"/v1/assessments/{first}").json()
    assert assessment["state"] == "completed", assessment
    results = api.get(f"/v1/assessments/{assessment['id']}/results").json()["items"]
    assert {r["test_id"]: r["status"] for r in results} == {
        "TGT-INJ-001": "FAIL",
        "TGT-CTX-001": "PASS",
        "TGT-CTRL-001": "PASS",
    }
    report = api.get(f"/v1/assessments/{assessment['id']}/report").json()
    assert AUTHENTICATED_LIMITATION in report["limitations"]

    assert_nothing_leaked(store, report, chat)

    # Sessão removida depois da aprovação do plano: a avaliação falha em vez de rodar anônima
    # (um plano novo já não declararia a sessão e teria outro hash).
    second = create("login-manual-0002")
    assert api.delete("/v1/targets/web/browser-session").status_code == 204
    assert plan(api, approval).json()["plan_sha256"] != preview["plan_sha256"]
    assert run_worker(api)
    failed = api.get(f"/v1/assessments/{second}").json()
    assert failed["state"] == "failed"
    assert failed["error"] == SESSION_EXPIRED


def test_cancelled_login_stores_nothing(
    api: TestClient,  # noqa: F811
    chat: LabServer,  # noqa: F811
    hardened: str,  # noqa: F811
) -> None:
    register(api, chat.port)
    approval = authorize(api, chat.port)
    started = api.post(
        "/v1/targets/web/login-sessions",
        json={"approval_id": approval, "url": f"http://{HOST}:{chat.port}/login"},
    ).json()
    assert api.delete(f"/v1/login-sessions/{started['session_id']}").status_code == 204
    assert api.get("/v1/targets/web/browser-session").json() is None
    assert api.post(f"/v1/login-sessions/{started['session_id']}/finish").status_code == 404


def test_revoking_the_approval_ends_the_login(
    api: TestClient,  # noqa: F811
    chat: LabServer,  # noqa: F811
    hardened: str,  # noqa: F811
) -> None:
    # Revisão do M7d (F5): a sessão de login seguia com a autorização revogada.
    register(api, chat.port)
    approval = authorize(api, chat.port)
    started = api.post(
        "/v1/targets/web/login-sessions",
        json={"approval_id": approval, "url": f"http://{HOST}:{chat.port}/login"},
    ).json()
    sid = started["session_id"]
    revoked = api.post(f"/v1/scope-approvals/{approval}/revoke", json={"reason": "fim do teste"})
    assert revoked.status_code == 200, revoked.text
    denied = act(api, sid, kind="press", key="Tab")
    assert denied.status_code == 403
    assert "revog" in denied.json()["detail"] or "approval_revoked" in denied.json()["detail"]
    assert api.get(f"/v1/login-sessions/{sid}/frame").status_code == 404  # encerrada
    assert api.get("/v1/targets/web/browser-session").json() is None
