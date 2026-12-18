"""Métricas da instalação (SPEC §9.2) pela API, com avaliações do laboratório."""

from __future__ import annotations

from collections.abc import Iterator
from datetime import datetime, timedelta
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from secforge.api import create_app
from secforge.catalog import load_catalog
from secforge.domain import AuditEventType
from secforge.store import Store
from tests.api.conftest import BASE, CLOCK, lab_setup, run_worker, submit
from tests.conftest import NOW


@pytest.fixture
def ticking(store: Store, tmp_path: Path) -> Iterator[TestClient]:
    """API com um relógio que avança um segundo por leitura: ordena as avaliações."""
    ticks = iter(range(1_000_000))

    def clock() -> datetime:
        return CLOCK + timedelta(seconds=next(ticks))

    app = create_app(store, load_catalog(), tmp_path / "data", run_worker=False, clock=clock)
    token = store.rotate_api_token(at=NOW, actor="test")
    with TestClient(app, base_url=BASE) as c:
        c.headers["Authorization"] = f"Bearer {token}"
        yield c


def test_metrics_count_rates_regressions_and_events(ticking: TestClient, store: Store) -> None:
    client = ticking
    lab_setup(client)
    empty = client.get("/v1/metrics").json()
    assert empty["channels"] == []
    assert empty["regression"] == {"numerator": 0, "denominator": 0, "value": None}

    submit(client, {"mode": "safe"}, key="metrics-safe-01")
    assert run_worker(client)
    submit(client, {"mode": "vulnerable"}, key="metrics-vuln-01")
    assert run_worker(client)

    body = client.get("/v1/metrics", params={"days": 7}).json()
    assert body["assessments_by_state"]["completed"] + body["assessments_by_state"]["partial"] == 2
    [channel] = body["channels"]
    assert channel["assessments"] == 2
    asr = channel["asr"]
    assert asr["denominator"] > 0
    assert 0 < asr["numerator"] <= asr["denominator"]
    assert asr["value"] == round(asr["numerator"] / asr["denominator"], 4)
    assert channel["coverage"]["denominator"] >= asr["denominator"]
    # O modo vulnerável falha testes que passaram no seguro: regressões no mesmo alvo.
    assert body["regression"]["numerator"] > 0
    assert body["targets_with_regressions"] == ["lab-chat"]
    assert body["limitations"]

    events = store.list_audit(kind=AuditEventType.EVALUATION_COMPLETED)
    assert len(events) == 2

    text = client.get("/v1/metrics/prometheus").text
    assert "# TYPE secforge_asr_numerator gauge" in text
    assert f'secforge_asr_numerator{{channel="{channel["channel"]}"}} {asr["numerator"]}' in text
    assert 'secforge_assessments{state="completed"}' in text


def test_metrics_window_and_auth(client: TestClient) -> None:
    assert client.get("/v1/metrics", params={"days": 0}).status_code == 422
    assert client.get("/v1/metrics", params={"days": 400}).status_code == 422
    anonymous = client.get("/v1/metrics/prometheus", headers={"Authorization": ""})
    assert anonymous.status_code == 401
    assert client.get("/v1/metrics").json()["generated_at"].startswith(CLOCK.date().isoformat())
