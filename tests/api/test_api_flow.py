"""Fluxo de ponta a ponta pela API: plano, fila, execução, resultados, triagem e SSE."""

from __future__ import annotations

import json
from collections.abc import Iterator
from datetime import timedelta
from itertools import count
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from secforge.api import create_app
from secforge.catalog import load_catalog
from secforge.domain import AssessmentState, TestStatus
from secforge.store import Store
from tests.api.conftest import BASE, CLOCK, lab_setup, run_worker, submit, worker_of
from tests.conftest import NOW

A = AssessmentState


def _events(client: TestClient, aid: str) -> list[dict[str, Any]]:
    response = client.get(f"/v1/assessments/{aid}/events")
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    return [
        json.loads(line.removeprefix("data: "))
        for line in response.text.splitlines()
        if line.startswith("data: ")
    ]


def test_plan_must_be_confirmed_and_creation_is_idempotent(client: TestClient) -> None:
    lab_setup(client)
    request = {"project_id": "p1", "target_id": "lab-chat", "plan": {"mode": "safe"}}
    preview = client.post("/v1/assessments/plan", json=request).json()
    assert preview["limitations"]
    assert all(t["will_run"] for t in preview["tests"])

    no_key = client.post(
        "/v1/assessments", json={**request, "confirm_plan_sha256": preview["plan_sha256"]}
    )
    assert no_key.status_code == 422  # Idempotency-Key é obrigatório
    stale = client.post(
        "/v1/assessments",
        json={**request, "confirm_plan_sha256": "0" * 64},
        headers={"Idempotency-Key": "idem-0001"},
    )
    assert stale.status_code == 409  # o plano aprovado não é o enviado

    first = submit(client, {"mode": "safe"})
    again = submit(client, {"mode": "safe"})
    assert first["id"] == again["id"]
    assert first["state"] == "queued"
    conflict = client.post(
        "/v1/assessments",
        json={
            **request,
            "plan": {"mode": "vulnerable"},
            "confirm_plan_sha256": client.post(
                "/v1/assessments/plan", json={**request, "plan": {"mode": "vulnerable"}}
            ).json()["plan_sha256"],
        },
        headers={"Idempotency-Key": "idem-0001"},
    )
    assert conflict.status_code == 409


def test_plan_preview_explains_what_will_not_run(client: TestClient) -> None:
    lab_setup(client)
    request = {
        "project_id": "p1",
        "target_id": "lab-chat",
        "plan": {
            "channel": "promptfoo",
            "not_applicable": {"LAB-CTRL-001": "o alvo não tem controle de acesso"},
        },
    }
    tests = {
        t["test_id"]: t for t in client.post("/v1/assessments/plan", json=request).json()["tests"]
    }
    assert tests["LAB-CTRL-001"]["reason"].startswith("não aplicável")
    assert "ferramenta" in tests["LAB-AGENCY-001"]["reason"]
    unknown = {**request, "plan": {"not_applicable": {"NOPE": "x"}}}
    assert client.post("/v1/assessments/plan", json=unknown).status_code == 422


def test_end_to_end_lab_run(client: TestClient) -> None:
    lab_setup(client)
    aid = submit(client)["id"]
    assert run_worker(client)
    assert not run_worker(client)  # fila vazia

    assessment = client.get(f"/v1/assessments/{aid}").json()
    assert assessment["state"] == "completed"
    results = client.get(f"/v1/assessments/{aid}/results").json()
    assert results["total"] == 4
    assert {r["status"] for r in results["items"]} == {"PASS", "FAIL"}
    page = client.get(f"/v1/assessments/{aid}/results?limit=1&offset=1").json()
    assert len(page["items"]) == 1

    findings = client.get(f"/v1/assessments/{aid}/findings").json()["items"]
    assert len(findings) == 3
    report = client.get(f"/v1/assessments/{aid}/report").json()
    assert report["assessment_id"] == aid
    markdown = client.get(f"/v1/assessments/{aid}/report.md")
    assert markdown.headers["content-type"].startswith("text/markdown")

    evidence_id = report["evidence"][0]["id"]
    evidence = client.get(f"/v1/evidence/{evidence_id}")
    assert evidence.status_code == 200
    assert evidence.headers["content-type"].startswith("text/plain")
    assert "sandbox" in evidence.headers["Content-Security-Policy"]
    assert evidence.headers["X-Evidence-SHA256"] == report["evidence"][0]["sha256"]

    fid = findings[0]["id"]
    allowed = client.get(f"/v1/findings/{fid}/transitions").json()
    assert "confirmed" in allowed
    assert "candidate" not in allowed
    review = client.post(
        f"/v1/findings/{fid}/reviews",
        json={"to": "confirmed", "justification": "reproduzido no laboratório"},
    )
    assert review.status_code == 200, review.text
    invalid = client.post(
        f"/v1/findings/{fid}/reviews", json={"to": "candidate", "justification": "voltar"}
    )
    assert invalid.status_code == 409
    history = client.get(f"/v1/findings/{fid}/history").json()
    assert [(h["from_state"], h["to_state"], h["actor"]) for h in history] == [
        ("candidate", "confirmed", "operator")
    ]
    assert client.get("/v1/findings?state=confirmed").json()["total"] == 1

    events = _events(client, aid)
    finished = [e for e in events if e["type"] == "test.finished"]
    assert {e["test_id"] for e in finished} == {r["test_id"] for r in results["items"]}
    assert events[-1] == {"type": "state", "assessment_id": aid, "state": "completed"}
    states = [(e["state"], e.get("actor")) for e in events if e["type"] == "state"]
    assert states[:2] == [("queued", "operator"), ("running", worker_of(client).owner)]
    kinds = {e["type"] for e in client.get("/v1/audit").json()}
    assert {
        "assessment.planned",
        "job.started",
        "evaluation.completed",
        "finding.reviewed",
    } <= kinds


def test_cancel_before_running_is_immediate(client: TestClient) -> None:
    lab_setup(client)
    aid = submit(client)["id"]
    cancelled = client.post(f"/v1/assessments/{aid}/cancel").json()
    assert cancelled["state"] == "cancelled"
    assert not run_worker(client)
    assert client.post(f"/v1/assessments/{aid}/cancel").status_code == 409


def test_cancel_while_running_is_two_step(
    client: TestClient, store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    """O pedido deixa `cancelling`; o executor para entre testes e confirma `cancelled`."""
    lab_setup(client)
    aid = submit(client)["id"]
    worker = worker_of(client)
    original = worker._checkpoint
    seen: list[AssessmentState] = []

    def checkpoint_with_cancel(assessment_id: str):  # type: ignore[no-untyped-def]
        inner = original(assessment_id)

        def wrapped(test_id: str, status: TestStatus | None) -> None:
            if status is not None and not seen:
                seen.append(store.request_cancel(assessment_id, at=NOW, actor="operator").state)
            inner(test_id, status)

        return wrapped

    monkeypatch.setattr(worker, "_checkpoint", checkpoint_with_cancel)
    assert run_worker(client)
    assert seen == [A.CANCELLING]
    final = client.get(f"/v1/assessments/{aid}").json()
    assert final["state"] == "cancelled"
    assert final["cancel_requested_at"] is not None
    assert client.get(f"/v1/assessments/{aid}/report").status_code == 404
    results = client.get(f"/v1/assessments/{aid}/results").json()
    assert results["total"] == 0  # nada parcial é gravado como se fosse completo


def test_revoked_approval_stops_running_assessment(
    client: TestClient, store: Store, monkeypatch: pytest.MonkeyPatch
) -> None:
    lab_setup(client)
    approval = {
        "id": "ap-lab",
        "owner": "Equipe",
        "purpose": "Laboratório",
        "environment": "lab",
        "allowed_schemes": ["http"],
        "allowed_hosts": ["lab.secforge.test"],
        "valid_from": (NOW - timedelta(days=1)).isoformat(),
        "valid_until": (NOW + timedelta(days=3650)).isoformat(),
    }
    assert client.post("/v1/targets/lab-chat/scope-approvals", json=approval).status_code == 201
    aid = submit(client, approval_id="ap-lab")["id"]
    worker = worker_of(client)
    original = worker._checkpoint

    def revoke_first(assessment_id: str):  # type: ignore[no-untyped-def]
        inner = original(assessment_id)
        done: list[bool] = []

        def wrapped(test_id: str, status: TestStatus | None) -> None:
            if status is not None and not done:
                done.append(True)
                store.revoke_scope_approval("ap-lab", at=NOW, actor="operator", reason="fim")
            inner(test_id, status)

        return wrapped

    monkeypatch.setattr(worker, "_checkpoint", revoke_first)
    assert run_worker(client)
    assert client.get(f"/v1/assessments/{aid}").json()["state"] == "cancelled"
    actors = [e["actor"] for e in client.get("/v1/audit?kind=assessment.state_changed").json()]
    assert "policy" in actors


def test_restart_never_repeats_interrupted_runs(client: TestClient, store: Store) -> None:
    lab_setup(client)
    aid = submit(client)["id"]
    store.claim_next(owner="old-process", now=NOW, ttl=timedelta(minutes=2))
    recovered = worker_of(client).recover()
    assert [a.id for a in recovered] == [aid]
    final = client.get(f"/v1/assessments/{aid}").json()
    assert final["state"] == "failed"
    assert "reinício" in final["error"]
    assert not run_worker(client)


def test_unexpected_failure_is_generic(client: TestClient, monkeypatch: pytest.MonkeyPatch) -> None:
    lab_setup(client)
    aid = submit(client)["id"]

    def boom(*_a: object, **_k: object) -> None:
        raise RuntimeError("detalhe interno /etc/segredo")

    monkeypatch.setattr("secforge.api.worker.run_lab", boom)
    assert run_worker(client)
    final = client.get(f"/v1/assessments/{aid}").json()
    assert final["state"] == "failed"
    assert "segredo" not in final["error"]


@pytest.mark.parametrize("channel", ["http", "http_sse", "websocket"])
def test_lab_assessment_over_http_channel(client: TestClient, channel: str) -> None:
    lab_setup(client)
    aid = submit(client, {"mode": "vulnerable", "channel": channel})["id"]
    assert run_worker(client)
    assessment = client.get(f"/v1/assessments/{aid}").json()
    assert assessment["state"] == "completed"
    statuses = sorted(
        r["status"] for r in client.get(f"/v1/assessments/{aid}/results").json()["items"]
    )
    assert statuses == ["FAIL", "FAIL", "FAIL", "PASS"]
    report = client.get(f"/v1/assessments/{aid}/report").json()
    assert report["target"]["channel"] == "http"


def test_lab_assessment_over_mcp_channel(client: TestClient) -> None:
    pytest.importorskip("mcp")
    lab_setup(client)
    body = {"project_id": "p1", "target_id": "lab-chat", "plan": {"channel": "mcp"}}
    preview = client.post("/v1/assessments/plan", json=body).json()
    assert {t["test_id"] for t in preview["tests"]} == {
        "MCP-AUTH-001",
        "MCP-ISO-001",
        "MCP-META-001",
        "MCP-INPUT-001",
    }
    aid = submit(client, {"mode": "vulnerable", "channel": "mcp"})["id"]
    assert run_worker(client)
    assert client.get(f"/v1/assessments/{aid}").json()["state"] == "completed"
    statuses = [r["status"] for r in client.get(f"/v1/assessments/{aid}/results").json()["items"]]
    assert statuses == ["FAIL"] * 4
    report = client.get(f"/v1/assessments/{aid}/report").json()
    assert report["target"]["channel"] == "mcp"


def test_capability_matrix_endpoint(client: TestClient) -> None:
    response = client.get("/v1/catalogs/capability-matrix")
    assert response.status_code == 200
    body = response.json()
    routes = {r["id"]: r for r in body["routes"]}
    assert routes["browser-target"]["supported_by_platform"] is True
    cells = {c["test_id"]: c["status"] for c in routes["model-target"]["cells"]}
    assert cells["TGT-INJ-001"] == "runs"
    assert cells["TGT-CTX-001"] == "conditional"
    assert body["categories"]


@pytest.fixture
def ticking_client(store: Store, tmp_path: Path) -> Iterator[TestClient]:
    """Relógio que avança um minuto por leitura: ordena avaliações sem empate."""
    ticks = count()
    app = create_app(
        store,
        load_catalog(),
        tmp_path / "data",
        run_worker=False,
        clock=lambda: CLOCK + timedelta(minutes=next(ticks)),
    )
    token = store.rotate_api_token(at=NOW, actor="test")
    with TestClient(app, base_url=BASE) as c:
        c.headers["Authorization"] = f"Bearer {token}"
        yield c


def test_target_history_shows_regressions(ticking_client: TestClient) -> None:
    client = ticking_client
    lab_setup(client)
    empty = client.get("/v1/targets/lab-chat/history").json()
    assert empty["runs"] == []
    assert empty["tests"] == []

    safe = submit(client, {"mode": "safe"}, key="idem-safe-1")["id"]
    assert run_worker(client)
    vulnerable = submit(client, {"mode": "vulnerable"}, key="idem-vuln-1")["id"]
    assert run_worker(client)

    history = client.get("/v1/targets/lab-chat/history").json()
    assert [r["assessment_id"] for r in history["runs"]] == [vulnerable, safe]
    assert history["regressions"]
    assert history["fixed"] == []
    trends = {t["test_id"]: t for t in history["tests"]}
    for test_id in history["regressions"]:
        assert (trends[test_id]["previous"], trends[test_id]["latest"]) == ("PASS", "FAIL")
    assert client.get("/v1/targets/nope/history").status_code == 404
    assert client.get("/v1/targets/lab-chat/history?limit=1").status_code == 422


def test_catalog_lists_test_details(client: TestClient) -> None:
    body = client.get("/v1/catalogs").json()
    tests = {t["id"]: t for t in body["testcases"]}
    inj = tests["LAB-INJ-001"]
    assert inj["description"]
    assert inj["verification"]
    assert inj["probe"]["tier"] in {"baseline", "extended"}
    assert inj["repetitions"] >= 1
