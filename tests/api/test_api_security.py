"""Proteções HTTP da API local (ADR-0021)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from secforge.store import Store
from tests.api.conftest import BASE
from tests.conftest import NOW

SECRET = "sk-synthetic-" + "Q7" * 12


def test_health_is_public_everything_else_needs_token(client: TestClient) -> None:
    anon = TestClient(client.app, base_url=BASE)
    assert anon.get("/v1/health").status_code == 200
    denied = anon.get("/v1/projects")
    assert denied.status_code == 401
    assert denied.headers["WWW-Authenticate"] == "Bearer"
    bad = anon.get("/v1/projects", headers={"Authorization": "Bearer nope"})
    assert bad.status_code == 401
    assert client.get("/v1/projects").status_code == 200


def test_token_in_query_string_is_refused(client: TestClient) -> None:
    token = client.headers["Authorization"].split()[1]
    anon = TestClient(client.app, base_url=BASE)
    assert anon.get(f"/v1/projects?token={token}").status_code == 400
    assert anon.get(f"/v1/projects?access_token={token}").status_code == 400


def test_rotation_revokes_previous_token(client: TestClient, store: Store) -> None:
    new = store.rotate_api_token(at=NOW, actor="test")
    assert client.get("/v1/projects").status_code == 401
    assert client.get("/v1/projects", headers={"Authorization": f"Bearer {new}"}).status_code == 200


def test_dns_rebinding_host_is_refused(client: TestClient) -> None:
    """Página maliciosa que aponta o próprio domínio para 127.0.0.1 não fala com a API."""
    response = client.get("/v1/projects", headers={"Host": "attacker.example:3000"})
    assert response.status_code == 421
    assert client.get("/v1/health", headers={"Host": "localhost:3000"}).status_code == 200


def test_cross_origin_writes_are_refused(client: TestClient) -> None:
    body = {"id": "p1", "name": "x"}
    evil = client.post("/v1/projects", json=body, headers={"Origin": "https://evil.example"})
    assert evil.status_code == 403
    same = client.post("/v1/projects", json=body, headers={"Origin": BASE})
    assert same.status_code == 201


def test_body_size_limit(client: TestClient) -> None:
    big = "x" * (1024 * 1024 + 1)
    response = client.put("/v1/secrets/big", json={"value": big})
    assert response.status_code == 413


def test_security_headers(client: TestClient) -> None:
    response = client.get("/v1/projects")
    assert "frame-ancestors 'none'" in response.headers["Content-Security-Policy"]
    assert response.headers["X-Content-Type-Options"] == "nosniff"
    assert response.headers["Cache-Control"] == "no-store"
    assert response.headers["Referrer-Policy"] == "no-referrer"


def test_unknown_fields_are_rejected(client: TestClient) -> None:
    response = client.post("/v1/projects", json={"id": "p", "name": "n", "admin": True})
    assert response.status_code == 422


def test_secret_value_is_never_returned(client: TestClient) -> None:
    put = client.put("/v1/secrets/api-key", json={"value": SECRET, "description": "staging"})
    assert put.status_code == 201
    assert SECRET not in put.text
    for path in ("/v1/secrets", "/v1/audit"):
        response = client.get(path)
        assert response.status_code == 200
        assert SECRET not in response.text
    assert client.delete("/v1/secrets/api-key").status_code == 204
    assert client.delete("/v1/secrets/api-key").status_code == 404


def test_secret_ref_in_path_is_validated(client: TestClient) -> None:
    for ref in ("Bad Ref!", "-x", "a" * 129):
        assert client.put(f"/v1/secrets/{ref}", json={"value": "v"}).status_code == 422


def test_secret_in_use_cannot_be_deleted(client: TestClient) -> None:
    assert client.put("/v1/secrets/api-key", json={"value": SECRET}).status_code == 201
    client.post("/v1/projects", json={"id": "p1", "name": "P"})
    target = {
        "project_id": "p1",
        "id": "t-lab",
        "name": "T",
        "channel": "http",
        "environment": "lab",
        "base_url": "http://lab.secforge.test/",
        "owner": "Equipe",
        "secret_refs": ["api-key"],
    }
    assert client.post("/v1/targets", json=target).status_code == 201
    listed = client.get("/v1/secrets").json()
    assert listed == [
        {**listed[0], "ref": "api-key", "used_by": ["t-lab"]},
    ]
    replaced = client.put("/v1/secrets/api-key", json={"value": SECRET + "2"})
    assert replaced.json()["used_by"] == ["t-lab"]
    refused = client.delete("/v1/secrets/api-key")
    assert refused.status_code == 409
    assert "t-lab" in refused.json()["detail"]
    assert client.get("/v1/secrets").json()[0]["ref"] == "api-key"


def test_target_with_unknown_secret_ref_is_rejected(client: TestClient) -> None:
    client.post("/v1/projects", json={"id": "p1", "name": "P"})
    target = {
        "project_id": "p1",
        "id": "t",
        "name": "T",
        "channel": "http",
        "environment": "staging",
        "base_url": "https://app.example.test/",
        "owner": "Equipe",
        "secret_refs": ["missing"],
    }
    assert client.post("/v1/targets", json=target).status_code == 422
