"""Sistema, interface estática e contrato OpenAPI consumido pela UI."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path

from fastapi.testclient import TestClient

from secforge.api import create_app
from secforge.catalog import load_catalog
from secforge.store import Store
from tests.api.conftest import BASE

ROOT = Path(__file__).resolve().parents[2]


def test_system_status(client: TestClient) -> None:
    body = client.get("/v1/system").json()
    assert body["healthy"] is True
    names = {c["name"] for c in body["checks"]}
    assert {"Catálogo", "Política de escopo", "Banco de dados", "Engine Promptfoo"} <= names
    promptfoo = next(c for c in body["checks"] if c["name"] == "Engine Promptfoo")
    assert promptfoo["required"] is False


def test_system_requires_token(client: TestClient) -> None:
    assert TestClient(client.app, base_url=BASE).get("/v1/system").status_code == 401


def test_without_ui_root_explains(client: TestClient) -> None:
    response = client.get("/")
    assert response.status_code == 200
    assert "interface não foi encontrada" in response.text


def test_ui_is_served_with_strict_csp(store: Store, tmp_path: Path) -> None:
    ui = tmp_path / "ui"
    (ui / "assets").mkdir(parents=True)
    (ui / "index.html").write_text("<!doctype html><title>SecForge</title>", encoding="utf-8")
    (ui / "assets" / "app.js").write_text("console.log(1)", encoding="utf-8")
    app = create_app(store, load_catalog(), tmp_path / "data", run_worker=False, ui_dir=ui)
    with TestClient(app, base_url=BASE) as c:
        page = c.get("/")  # pública: sem token, só HTML estático
        assert page.status_code == 200
        assert "SecForge" in page.text
        assert "script-src 'self'" in page.headers["Content-Security-Policy"]
        assert c.get("/assets/app.js").status_code == 200
        assert c.get("/v1/projects").status_code == 401  # API continua exigindo token
        assert c.get("/", headers={"Host": "evil.example"}).status_code == 421


def test_openapi_for_ui_is_up_to_date() -> None:
    """Mudou a API? Rode `scripts/export_openapi.py` e regenere o cliente da UI."""
    result = subprocess.run(  # noqa: S603
        [sys.executable, str(ROOT / "scripts" / "export_openapi.py"), "--check"],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 0, result.stdout
