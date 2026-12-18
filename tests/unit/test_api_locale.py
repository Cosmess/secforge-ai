"""Idioma das mensagens de erro da API por requisição (ADR-0041)."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from secforge.api import create_app
from secforge.catalog import load_catalog
from secforge.store import Store
from tests.conftest import NOW

BASE = "http://127.0.0.1:3000"


@pytest.fixture
def anon(store: Store, tmp_path: Path) -> Iterator[TestClient]:
    """Cliente sem token: toda rota `/v1` protegida responde 401."""
    app = create_app(store, load_catalog(), tmp_path / "data", run_worker=False, clock=lambda: NOW)
    store.rotate_api_token(at=NOW, actor="test")
    with TestClient(app, base_url=BASE) as c:
        yield c


def test_english_detail_and_content_language(anon: TestClient) -> None:
    response = anon.get("/v1/projects", headers={"Accept-Language": "en"})
    assert response.status_code == 401
    assert response.json() == {"detail": "missing or invalid token"}
    assert response.headers["Content-Language"] == "en"
    assert "Accept-Language" in response.headers["Vary"]


def test_russian_detail(anon: TestClient) -> None:
    response = anon.get("/v1/projects", headers={"Accept-Language": "ru-RU,ru;q=0.9"})
    assert response.status_code == 401
    assert response.json() == {"detail": "токен отсутствует или недействителен"}
    assert response.headers["Content-Language"] == "ru"


def test_portuguese_without_header(anon: TestClient) -> None:
    response = anon.get("/v1/projects")
    assert response.status_code == 401
    assert response.json() == {"detail": "token ausente ou inválido"}
    assert response.headers["Content-Language"] == "pt-BR"
    assert "Accept-Language" in response.headers["Vary"]


def test_route_error_follows_request_language(store: Store, tmp_path: Path) -> None:
    """`HTTPException` das rotas também segue o idioma da requisição."""
    app = create_app(store, load_catalog(), tmp_path / "data", run_worker=False, clock=lambda: NOW)
    token = store.rotate_api_token(at=NOW, actor="test")
    with TestClient(app, base_url=BASE) as c:
        c.headers["Authorization"] = f"Bearer {token}"
        en = c.get("/v1/assessments/nope/report-draft", headers={"Accept-Language": "en"})
        pt = c.get("/v1/assessments/nope/report-draft")
    assert en.status_code == pt.status_code == 404
    assert en.json() == {"detail": "assessment has no draft"}
    assert pt.json() == {"detail": "avaliação sem rascunho"}
