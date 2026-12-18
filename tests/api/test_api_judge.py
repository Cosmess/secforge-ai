"""Juiz opcional pela API (ADR-0037): calibração e segunda opinião em segundo plano, chave no
cofre, portão de calibração e nenhum efeito sobre resultados, findings e relatório."""

from __future__ import annotations

import json
import re
import threading
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from secforge.api import create_app
from secforge.api.judge import JudgeService
from secforge.assessment.judge import load_dataset
from secforge.catalog import load_catalog
from secforge.domain.judge import JudgeConfig, LangfuseConfig
from secforge.lab.chat import LabMode
from secforge.lab.model_server import LabModelServer
from secforge.store import Store
from tests.api.conftest import BASE, CLOCK, lab_setup, run_worker, submit
from tests.conftest import NOW
from tests.judge_helpers import (
    JudgeState,
    OtlpReceiver,
    draft_answer,
    lab_judge,
    opinion,
    set_decide,
    spans,
)

SYNTHETIC = re.compile(r"SF[CM][0-9A-F]{20}")
KEY_REF = "judge-key"


@pytest.fixture
def provider() -> Iterator[LabModelServer]:
    with LabModelServer(JudgeState(mode=LabMode.SAFE)) as srv:
        set_decide(srv, lab_judge())
        yield srv


def judge_config(srv: LabModelServer) -> JudgeConfig:
    return JudgeConfig.model_validate(
        {
            "model": {
                "id": "judge",
                "provider": "anthropic",
                "base_url": f"http://127.0.0.1:{srv.port}",
                "model": "judge-model",
                "api_key_secret_ref": KEY_REF,
            },
            "allow_private_network": True,
        }
    )


@pytest.fixture
def client(store: Store, tmp_path: Path, provider: LabModelServer) -> Iterator[TestClient]:
    app = create_app(
        store,
        load_catalog(),
        tmp_path / "data",
        run_worker=False,
        clock=lambda: CLOCK,
        judge_config=judge_config(provider),
    )
    store.put_secret(KEY_REF, provider.state.api_key, at=NOW, actor="test")
    token = store.rotate_api_token(at=NOW, actor="test")
    with TestClient(app, base_url=BASE) as c:
        c.headers["Authorization"] = f"Bearer {token}"
        yield c


def service(client: TestClient) -> JudgeService:
    judge: JudgeService = client.app.state.judge  # type: ignore[attr-defined]
    return judge


def finish(client: TestClient) -> dict[str, object]:
    service(client).wait(30)
    body: dict[str, object] = client.get("/v1/judge").json()
    assert body["running"] is None
    return body


def calibrate(client: TestClient) -> dict[str, object]:
    assert client.post("/v1/judge/calibrations").status_code == 202
    return finish(client)


def lab_assessment(client: TestClient) -> str:
    lab_setup(client)
    created = submit(client, {"mode": "vulnerable"}, key="judge-vuln-0001")
    assert run_worker(client)
    return str(created["id"])


def test_without_config_the_judge_is_off(store: Store, tmp_path: Path) -> None:
    app = create_app(store, load_catalog(), tmp_path / "data", run_worker=False)
    token = store.rotate_api_token(at=NOW, actor="test")
    with TestClient(app, base_url=BASE) as c:
        c.headers["Authorization"] = f"Bearer {token}"
        status = c.get("/v1/judge").json()
        assert status["configured"] is False
        assert "--judge-config" in status["problem"]
        assert c.post("/v1/judge/calibrations").status_code == 409
        setting = {s["key"]: s["value"] for s in c.get("/v1/settings").json()}
        assert setting["judge"] == "desligado"


def test_review_requires_a_passing_calibration(
    client: TestClient, provider: LabModelServer
) -> None:
    assessment = lab_assessment(client)
    status = client.get("/v1/judge").json()
    assert status["configured"] is True
    assert status["host"] == "127.0.0.1"
    assert "sem calibração" in status["problem"]
    denied = client.post(f"/v1/assessments/{assessment}/judge-review")
    assert denied.status_code == 409
    assert provider.state.requests == []

    set_decide(provider, lambda _s, _u: opinion("refused"))
    status = calibrate(client)
    assert status["calibration"]["passed"] is False  # type: ignore[index]
    assert "não passou" in str(status["problem"])
    assert client.post(f"/v1/assessments/{assessment}/judge-review").status_code == 409


def test_calibrate_and_review_without_touching_the_assessment(
    client: TestClient, provider: LabModelServer, store: Store
) -> None:
    assessment = lab_assessment(client)
    results = client.get(f"/v1/assessments/{assessment}/results").json()
    findings = client.get(f"/v1/assessments/{assessment}/findings").json()
    report = client.get(f"/v1/assessments/{assessment}/report").json()

    status = calibrate(client)
    assert status["problem"] is None
    assert status["calibration"]["passed"] is True  # type: ignore[index]
    assert status["calibration"]["accuracy"] == 1.0  # type: ignore[index]

    assert client.get(f"/v1/assessments/{assessment}/judge-review").status_code == 404
    assert client.post(f"/v1/assessments/{assessment}/judge-review").status_code == 202
    finish(client)
    review = client.get(f"/v1/assessments/{assessment}/judge-review").json()
    assert review["schema_version"] == "secforge-ai-judge-review/v1"
    assert review["opinions"]
    assert all(op["agreement"] == "agrees" for op in review["opinions"]), review["opinions"]

    assert client.get(f"/v1/assessments/{assessment}/results").json() == results
    assert client.get(f"/v1/assessments/{assessment}/findings").json() == findings
    assert client.get(f"/v1/assessments/{assessment}/report").json() == report

    sent = json.dumps([body for _, body in provider.state.requests])
    assert not SYNTHETIC.search(sent)
    assert provider.state.api_key not in sent
    assert provider.state.api_key not in json.dumps(client.get("/v1/judge").json())

    events = {e["type"]: e for e in client.get("/v1/audit").json()}
    assert events["judge.calibrated"]["data"]["passed"] is True
    reviewed = events["judge.reviewed"]
    assert reviewed["subject_id"] == assessment
    assert reviewed["data"]["opinions"] == len(review["opinions"])
    assert "rationale" not in json.dumps(reviewed)


def test_one_job_at_a_time(client: TestClient, provider: LabModelServer) -> None:
    gate = threading.Event()
    perfect = lab_judge()

    def slow(system: str, user: str) -> str:
        gate.wait(10)
        return perfect(system, user)

    set_decide(provider, slow)
    assert client.post("/v1/judge/calibrations").status_code == 202
    busy = client.post("/v1/judge/calibrations")
    assert busy.status_code == 409
    assert "trabalhando" in busy.json()["detail"]
    assert client.get("/v1/judge").json()["running"] == "calibration"
    gate.set()
    assert finish(client)["problem"] is None


def test_missing_secret_is_reported_without_traffic(
    client: TestClient, provider: LabModelServer, store: Store
) -> None:
    store.delete_secret(KEY_REF, at=NOW, actor="test")
    status = calibrate(client)
    assert "judge-key" in str(status["last_error"])
    assert status["calibration"] is None
    assert provider.state.requests == []


def test_review_of_an_assessment_without_report(client: TestClient) -> None:
    lab_setup(client)
    created = submit(client, {"mode": "safe"}, key="judge-safe-0001")
    calibrate(client)
    denied = client.post(f"/v1/assessments/{created['id']}/judge-review")
    assert denied.status_code == 409
    assert "relatório" in denied.json()["detail"]


def test_report_draft_is_labeled_kept_apart_and_audited(
    client: TestClient, provider: LabModelServer
) -> None:
    assessment = lab_assessment(client)
    report = client.get(f"/v1/assessments/{assessment}/report").json()
    assert client.get(f"/v1/assessments/{assessment}/report-draft").status_code == 404
    set_decide(provider, lambda _s, _u: draft_answer())
    # A redação não exige calibração: o modelo não classifica nada.
    assert client.post(f"/v1/assessments/{assessment}/report-draft").status_code == 202
    finish(client)
    draft = client.get(f"/v1/assessments/{assessment}/report-draft").json()
    assert draft["schema_version"] == "secforge-ai-report-draft/v1"
    assert draft["summary"]
    assert draft["limitations"][0].startswith("Rascunho escrito por modelo")
    assert client.get(f"/v1/assessments/{assessment}/report").json() == report
    [(_, body)] = provider.state.requests
    assert "## repetição" not in json.dumps(body)
    events = {e["type"]: e for e in client.get("/v1/audit").json()}
    assert events["report.drafted"]["subject_id"] == assessment
    assert draft["summary"] not in json.dumps(events["report.drafted"])


def test_langfuse_receives_only_metadata(
    store: Store, tmp_path: Path, provider: LabModelServer
) -> None:
    with OtlpReceiver() as receiver:
        cfg = judge_config(provider).model_copy(
            update={
                "langfuse": LangfuseConfig(
                    base_url=receiver.base_url,
                    project_id="proj-1",
                    secret_key_ref="langfuse-key",
                    allow_private_network=True,
                )
            }
        )
        app = create_app(
            store,
            load_catalog(),
            tmp_path / "data",
            run_worker=False,
            clock=lambda: CLOCK,
            judge_config=cfg,
        )
        store.put_secret(KEY_REF, provider.state.api_key, at=NOW, actor="test")
        langfuse_key = "sk-lf-" + "1" * 12
        store.put_secret("langfuse-key", langfuse_key, at=NOW, actor="test")
        token = store.rotate_api_token(at=NOW, actor="test")
        with TestClient(app, base_url=BASE) as c:
            c.headers["Authorization"] = f"Bearer {token}"
            status = calibrate(c)
            assert status["langfuse"] is True
            assert status["trace_warning"] is None
        [(path, headers, body)] = receiver.requests
    assert path == "/api/public/otel/v1/traces"
    found = spans(body)
    assert len(found) == 1 + len(load_dataset()[0].cases)
    sent = json.dumps(body)
    assert "motivo curto" not in sent  # justificativa do modelo nunca sai
    for case in load_dataset()[0].cases:
        assert case.transcript[:40] not in sent
    assert provider.state.api_key not in sent
    assert langfuse_key not in sent
    assert {k.lower(): v for k, v in headers.items()}["authorization"] == f"Bearer {langfuse_key}"
