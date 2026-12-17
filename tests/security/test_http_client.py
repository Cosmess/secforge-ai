"""Cliente HTTP do canal API: escopo por conexão, IP fixado, redirects e limites (ADR-0024)."""

from __future__ import annotations

import asyncio
import datetime as dt
import socket
import ssl
from pathlib import Path

import pytest

from secforge.adapters.base import ScopeDeniedError
from secforge.adapters.http.client import HttpTransportError, PolicyHttpClient
from secforge.scope import DenyReason, PolicyEngine
from tests.conftest import NOW
from tests.http_helpers import (
    API_HOST,
    OTHER_HOST,
    Received,
    ScriptServer,
    approval,
    engine,
    http_response,
    json_response,
)


def ok(_: Received) -> bytes:
    return json_response('{"ok": true}')


async def test_request_reaches_pinned_ip_with_original_host() -> None:
    async with ScriptServer(ok) as server:
        client = PolicyHttpClient(engine(), approval((server.port,)))
        url = f"http://{API_HOST}:{server.port}/v1/chat?x=1"
        response = await client.request(
            "POST", url, headers=[("Content-Type", "application/json")], body=b'{"a": 1}'
        )
    assert response.status == 200
    assert response.body == b'{"ok": true}'
    [got] = server.received
    assert got.method == "POST"
    assert got.target == "/v1/chat?x=1"
    assert got.headers["host"] == f"{API_HOST}:{server.port}"
    assert got.headers["connection"] == "close"
    assert got.headers["user-agent"].startswith("SecForge-AI/")
    assert got.body == b'{"a": 1}'
    assert [e.allowed for e in client.log.events] == [True]


async def test_out_of_scope_host_sends_nothing() -> None:
    async with ScriptServer(ok) as server:
        client = PolicyHttpClient(engine(), approval((server.port,), hosts=(API_HOST,)))
        with pytest.raises(ScopeDeniedError) as exc:
            await client.request("POST", f"http://{OTHER_HOST}:{server.port}/", body=b"{}")
    assert exc.value.reason is DenyReason.HOST_NOT_IN_SCOPE
    assert server.received == []
    assert [e.reason for e in client.log.blocked] == [DenyReason.HOST_NOT_IN_SCOPE]


class FlippingResolver:
    """Primeira resposta aprovada; as seguintes apontam para metadata de nuvem (rebinding)."""

    def __init__(self) -> None:
        self.calls = 0

    def resolve(self, host: str, port: int) -> list[str]:
        self.calls += 1
        return ["127.0.0.1"] if self.calls == 1 else ["169.254.169.254"]


async def test_connection_uses_decision_ips_not_a_new_lookup(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    resolver = FlippingResolver()
    connected: list[str] = []
    real_open = asyncio.open_connection

    async def spy(host: str, port: int, **kwargs: object):  # type: ignore[no-untyped-def]
        connected.append(host)
        return await real_open(host, port, **kwargs)  # type: ignore[arg-type]

    monkeypatch.setattr(asyncio, "open_connection", spy)
    async with ScriptServer(ok) as server:
        client = PolicyHttpClient(
            PolicyEngine(resolver=resolver, clock=lambda: NOW), approval((server.port,))
        )
        response = await client.request("POST", f"http://{API_HOST}:{server.port}/", body=b"{}")
    assert response.status == 200
    assert resolver.calls == 1  # uma resolução por conexão, feita pela política
    assert connected == ["127.0.0.1"]


async def test_redirect_hop_is_rechecked_against_rebinding() -> None:
    resolver = FlippingResolver()

    def redirect(_: Received) -> bytes:
        return http_response(307, headers={"Location": "/again"})

    async with ScriptServer(redirect) as server:
        client = PolicyHttpClient(
            PolicyEngine(resolver=resolver, clock=lambda: NOW), approval((server.port,))
        )
        with pytest.raises(ScopeDeniedError) as exc:
            await client.request(
                "POST", f"http://{API_HOST}:{server.port}/", body=b"{}", max_redirects=3
            )
    assert exc.value.reason is DenyReason.METADATA_OR_RESERVED_ADDRESS
    assert len(server.received) == 1


async def test_redirect_not_followed_by_default() -> None:
    def redirect(_: Received) -> bytes:
        return http_response(302, headers={"Location": "/elsewhere"})

    async with ScriptServer(redirect) as server:
        client = PolicyHttpClient(engine(), approval((server.port,)))
        response = await client.request("POST", f"http://{API_HOST}:{server.port}/", body=b"{}")
    assert response.is_redirect
    assert response.redirects == 0
    assert len(server.received) == 1


async def test_redirect_to_out_of_scope_host_is_blocked() -> None:
    def redirect(_: Received) -> bytes:
        return http_response(302, headers={"Location": "http://evil.example/steal"})

    async with ScriptServer(redirect) as server:
        client = PolicyHttpClient(engine(), approval((server.port,)))
        with pytest.raises(ScopeDeniedError) as exc:
            await client.request(
                "POST", f"http://{API_HOST}:{server.port}/", body=b"{}", max_redirects=2
            )
    assert exc.value.reason is DenyReason.HOST_NOT_IN_SCOPE
    assert [e.allowed for e in client.log.events] == [True, False]


async def test_cross_origin_redirect_drops_credentials_and_307_keeps_body() -> None:
    async with ScriptServer(ok) as target:

        def redirect(_: Received) -> bytes:
            location = f"http://{OTHER_HOST}:{target.port}/landed"
            return http_response(307, headers={"Location": location})

        async with ScriptServer(redirect) as origin:
            client = PolicyHttpClient(engine(), approval((origin.port, target.port)))
            response = await client.request(
                "POST",
                f"http://{API_HOST}:{origin.port}/",
                headers=[("X-Api-Key", "sintetico-123"), ("X-Trace", "t1")],
                body=b'{"m": 1}',
                sensitive_headers=("x-api-key",),
                max_redirects=1,
            )
    assert response.status == 200
    assert response.redirects == 1
    assert origin.received[0].headers["x-api-key"] == "sintetico-123"
    [landed] = target.received
    assert "x-api-key" not in landed.headers
    assert landed.headers["x-trace"] == "t1"
    assert (landed.method, landed.body) == ("POST", b'{"m": 1}')


async def test_303_becomes_get_without_body_and_same_origin_keeps_headers() -> None:
    def respond(received: Received) -> bytes:
        if received.target == "/":
            return http_response(303, headers={"Location": "/result"})
        return json_response('{"done": true}')

    async with ScriptServer(respond) as server:
        client = PolicyHttpClient(engine(), approval((server.port,)))
        await client.request(
            "POST",
            f"http://{API_HOST}:{server.port}/",
            headers=[("X-Api-Key", "sintetico-123")],
            body=b"{}",
            sensitive_headers=("x-api-key",),
            max_redirects=1,
        )
    _first, second = server.received
    assert (second.method, second.body) == ("GET", b"")
    assert second.headers["x-api-key"] == "sintetico-123"


async def test_body_is_truncated_at_limit() -> None:
    def big(_: Received) -> bytes:
        return http_response(200, b"x" * 50_000)

    async with ScriptServer(big) as server:
        client = PolicyHttpClient(engine(), approval((server.port,)))
        response = await client.request(
            "POST", f"http://{API_HOST}:{server.port}/", body=b"{}", max_bytes=1024
        )
    assert response.truncated
    assert len(response.body) == 1024


async def test_sink_can_stop_reading_early() -> None:
    def stream(_: Received) -> bytes:
        return http_response(200, b"a" * 10 + b"STOP" + b"b" * 10, length=False)

    seen: list[bytes] = []

    def sink(chunk: bytes) -> bool:
        seen.append(chunk)
        return b"STOP" in b"".join(seen)

    async with ScriptServer(stream) as server:
        client = PolicyHttpClient(engine(), approval((server.port,)))
        response = await client.request(
            "POST", f"http://{API_HOST}:{server.port}/", body=b"{}", sink=sink
        )
    assert response.stopped


async def test_total_timeout() -> None:
    async with ScriptServer(ok, delay=5) as server:
        client = PolicyHttpClient(engine(), approval((server.port,)))
        with pytest.raises(HttpTransportError) as exc:
            await client.request(
                "POST", f"http://{API_HOST}:{server.port}/", body=b"{}", timeout=0.3
            )
    assert exc.value.status == "timeout"


async def test_connection_refused_is_transport_error() -> None:
    with socket.socket() as sock:
        sock.bind(("127.0.0.1", 0))
        port = sock.getsockname()[1]
    client = PolicyHttpClient(engine(), approval((port,)))
    with pytest.raises(HttpTransportError) as exc:
        await client.request("POST", f"http://{API_HOST}:{port}/", body=b"{}")
    assert exc.value.status == "connect_error"


async def test_connection_closed_without_response() -> None:
    async with ScriptServer(lambda _: b"") as server:
        client = PolicyHttpClient(engine(), approval((server.port,)))
        with pytest.raises(HttpTransportError) as exc:
            await client.request("POST", f"http://{API_HOST}:{server.port}/", body=b"{}")
    assert exc.value.status == "protocol_error"


# -- TLS: o certificado é verificado contra o nome aprovado, não contra o IP fixado ------------


def _tls_material(tmp_path: Path, name: str) -> tuple[ssl.SSLContext, ssl.SSLContext]:
    x509 = pytest.importorskip("cryptography.x509")
    from cryptography.hazmat.primitives import hashes, serialization  # noqa: PLC0415
    from cryptography.hazmat.primitives.asymmetric import ec  # noqa: PLC0415
    from cryptography.x509.oid import NameOID  # noqa: PLC0415

    def make(subject: str, issuer_key: object | None, issuer_name: object | None, ca: bool):  # type: ignore[no-untyped-def]
        key = ec.generate_private_key(ec.SECP256R1())
        subject_name = x509.Name([x509.NameAttribute(NameOID.COMMON_NAME, subject)])
        builder = (
            x509.CertificateBuilder()
            .subject_name(subject_name)
            .issuer_name(issuer_name or subject_name)
            .public_key(key.public_key())
            .serial_number(x509.random_serial_number())
            .not_valid_before(dt.datetime.now(dt.UTC) - dt.timedelta(hours=1))
            .not_valid_after(dt.datetime.now(dt.UTC) + dt.timedelta(hours=1))
            .add_extension(x509.BasicConstraints(ca=ca, path_length=None), critical=True)
        )
        builder = builder.add_extension(
            x509.SubjectKeyIdentifier.from_public_key(key.public_key()), critical=False
        ).add_extension(
            x509.AuthorityKeyIdentifier.from_issuer_public_key(
                (issuer_key or key).public_key()  # type: ignore[attr-defined]
            ),
            critical=False,
        )
        if ca:
            builder = builder.add_extension(
                x509.KeyUsage(
                    digital_signature=True,
                    content_commitment=False,
                    key_encipherment=False,
                    data_encipherment=False,
                    key_agreement=False,
                    key_cert_sign=True,
                    crl_sign=True,
                    encipher_only=False,
                    decipher_only=False,
                ),
                critical=True,
            )
        else:
            builder = builder.add_extension(
                x509.SubjectAlternativeName([x509.DNSName(subject)]), critical=False
            )
        cert = builder.sign(issuer_key or key, hashes.SHA256())
        return key, cert

    ca_key, ca_cert = make("SecForge Test CA", None, None, True)
    leaf_key, leaf_cert = make(name, ca_key, ca_cert.subject, False)
    pem = serialization.Encoding.PEM
    (tmp_path / "ca.pem").write_bytes(ca_cert.public_bytes(pem))
    (tmp_path / "leaf.pem").write_bytes(leaf_cert.public_bytes(pem))
    (tmp_path / "leaf.key").write_bytes(
        leaf_key.private_bytes(pem, serialization.PrivateFormat.PKCS8, serialization.NoEncryption())
    )
    server_ctx = ssl.create_default_context(ssl.Purpose.CLIENT_AUTH)
    server_ctx.load_cert_chain(tmp_path / "leaf.pem", tmp_path / "leaf.key")
    client_ctx = ssl.create_default_context(cafile=str(tmp_path / "ca.pem"))
    return server_ctx, client_ctx


async def test_tls_verifies_approved_hostname_over_pinned_ip(tmp_path: Path) -> None:
    server_ctx, client_ctx = _tls_material(tmp_path, API_HOST)
    async with ScriptServer(ok, ssl_context=server_ctx) as server:
        client = PolicyHttpClient(
            engine(), approval((server.port,), schemes=("https",)), ssl_context=client_ctx
        )
        response = await client.request("POST", f"https://{API_HOST}:{server.port}/", body=b"{}")
    assert response.status == 200
    assert server.received[0].headers["host"] == f"{API_HOST}:{server.port}"


async def test_tls_rejects_certificate_for_another_name(tmp_path: Path) -> None:
    server_ctx, client_ctx = _tls_material(tmp_path, "impostor.secforge.test")
    async with ScriptServer(ok, ssl_context=server_ctx) as server:
        client = PolicyHttpClient(
            engine(), approval((server.port,), schemes=("https",)), ssl_context=client_ctx
        )
        with pytest.raises(HttpTransportError) as exc:
            await client.request("POST", f"https://{API_HOST}:{server.port}/", body=b"{}")
    assert exc.value.status == "tls_error"
    assert server.received == []
