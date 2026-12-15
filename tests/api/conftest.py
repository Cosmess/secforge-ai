from __future__ import annotations

from collections.abc import Iterator
from datetime import timedelta
from pathlib import Path
from typing import Any

import pytest
from fastapi.testclient import TestClient

from secforge.api import create_app
from secforge.api.worker import AssessmentWorker
from secforge.catalog import load_catalog
from secforge.store import Store
from tests.conftest import NOW

BASE = "http://127.0.0.1:3000"
CLOCK = NOW + timedelta(hours=1)
"""Relógio fixo da API nos testes: decisões de escopo não dependem da hora real."""


@pytest.fixture
def client(store: Store, tmp_path: Path) -> Iterator[TestClient]:
    """API com a fila parada: os testes executam o worker passo a passo (`run_worker`)."""
    app = create_app(
        store, load_catalog(), tmp_path / "data", run_worker=False, clock=lambda: CLOCK
    )
    token = store.rotate_api_token(at=NOW, actor="test")
    with TestClient(app, base_url=BASE) as c:
        c.headers["Authorization"] = f"Bearer {token}"
        yield c


def worker_of(client: TestClient) -> AssessmentWorker:
    w: AssessmentWorker = client.app.state.worker  # type: ignore[attr-defined]
    return w


def run_worker(client: TestClient) -> bool:
    assert client.portal is not None
    return bool(client.portal.call(worker_of(client).run_once))


def lab_setup(client: TestClient) -> None:
    assert client.post("/v1/projects", json={"id": "p1", "name": "Projeto"}).status_code == 201
    target = {
        "project_id": "p1",
        "id": "lab-chat",
        "name": "Chat do laboratório",
        "channel": "http",
        "environment": "lab",
        "base_url": "http://lab.secforge.test/",
        "owner": "Equipe",
    }
    assert client.post("/v1/targets", json=target).status_code == 201


def submit(
    client: TestClient,
    plan: dict[str, Any] | None = None,
    key: str = "idem-0001",
    approval_id: str | None = None,
) -> dict[str, Any]:
    request: dict[str, Any] = {
        "project_id": "p1",
        "target_id": "lab-chat",
        "approval_id": approval_id,
        "plan": plan or {"mode": "vulnerable"},
    }
    preview = client.post("/v1/assessments/plan", json=request)
    assert preview.status_code == 200, preview.text
    created = client.post(
        "/v1/assessments",
        json={**request, "confirm_plan_sha256": preview.json()["plan_sha256"]},
        headers={"Idempotency-Key": key},
    )
    assert created.status_code == 202, created.text
    body: dict[str, Any] = created.json()
    return body
