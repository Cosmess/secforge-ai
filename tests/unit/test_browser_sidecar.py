"""Modo endurecido sem Chromium: endpoint, credencial do egress proxy e comando do sidecar."""

from __future__ import annotations

import asyncio
import base64
import json

import pytest
from typer.testing import CliRunner

from secforge.adapters.browser.egress import EgressProxy, random_credentials
from secforge.adapters.browser.sidecar import (
    BLACKHOLE_PROXY,
    ENDPOINT_ENV,
    HOST_RESOLVER_FLAG,
    PROXY_NAME_ENV,
    BrowserEndpointError,
    BrowserRuntime,
    ServerConfig,
    chromium_args,
    local_address_toward,
    valid_hostname,
)
from secforge.cli.app import app
from secforge.lab import lab_policy_engine, lab_scope_approval


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://browser:3001/x",
        "ws://browser/x",
        "ws://:3001/x",
        "ws://user:pw@browser:3001/x",
        "ws://browser:3001/x?token=1",
        "ws://browser:3001/x#frag",
    ],
)
def test_endpoint_rejects_anything_but_plain_ws(endpoint: str) -> None:
    with pytest.raises(BrowserEndpointError):
        BrowserRuntime(endpoint=endpoint)


def test_runtime_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv(ENDPOINT_ENV, raising=False)
    assert not BrowserRuntime.from_env().remote
    assert BrowserRuntime.from_env().proxy_host() == "127.0.0.1"
    monkeypatch.setenv(ENDPOINT_ENV, "  ")
    assert not BrowserRuntime.from_env().remote
    monkeypatch.setenv(ENDPOINT_ENV, "ws://127.0.0.1:3001/secforge-browser")
    runtime = BrowserRuntime.from_env()
    assert runtime.remote
    assert runtime.label == "sidecar (modo endurecido)"
    assert runtime.proxy_host() == "127.0.0.1"


def test_local_address_toward_loopback_sends_nothing() -> None:
    assert local_address_toward("127.0.0.1", 9) == "127.0.0.1"


def test_unresolvable_sidecar_is_a_clear_error() -> None:
    runtime = BrowserRuntime(endpoint="ws://browser.invalid:3001/x")
    with pytest.raises(BrowserEndpointError, match="resolver"):
        runtime.proxy_host()


def test_context_proxy_carries_session_credentials() -> None:
    proxy = EgressProxy(
        lab_policy_engine(), lab_scope_approval(), credentials=("sf-user", "sf-password")
    )
    assert BrowserRuntime().context_proxy(proxy) is None

    async def scenario() -> None:
        await proxy.start()
        try:
            settings = BrowserRuntime(endpoint="ws://127.0.0.1:3001/x").context_proxy(proxy)
            assert settings is not None
            assert settings["server"] == proxy.url
            assert settings["bypass"] == "<-loopback>"
            assert settings.get("username") == "sf-user"
            assert settings.get("password") == "sf-password"
        finally:
            await proxy.stop()

    asyncio.run(scenario())


def test_remote_proxy_without_credentials_is_refused() -> None:
    proxy = EgressProxy(lab_policy_engine(), lab_scope_approval())
    with pytest.raises(RuntimeError, match="credencial"):
        BrowserRuntime(endpoint="ws://127.0.0.1:3001/x").context_proxy(proxy)


def test_random_credentials_are_fresh() -> None:
    first, second = random_credentials(), random_credentials()
    assert first != second
    assert len(first[1]) >= 32


async def _ask(proxy: EgressProxy, auth: str | None) -> bytes:
    host, port = proxy.address
    reader, writer = await asyncio.open_connection(host, port)
    head = "GET http://outside.example.test/ HTTP/1.1\r\nHost: outside.example.test\r\n"
    if auth is not None:
        head += f"Proxy-Authorization: {auth}\r\n"
    writer.write((head + "\r\n").encode())
    await writer.drain()
    data = await reader.read(4096)
    writer.close()
    await writer.wait_closed()
    return data


def _basic(user: str, password: str) -> str:
    return "Basic " + base64.b64encode(f"{user}:{password}".encode()).decode()


def test_egress_proxy_requires_the_session_credential() -> None:
    user, password = random_credentials()

    async def scenario() -> None:
        async with EgressProxy(
            lab_policy_engine(), lab_scope_approval(), credentials=(user, password)
        ) as proxy:
            missing = await _ask(proxy, None)
            wrong = await _ask(proxy, _basic(user, password + "x"))
            other_scheme = await _ask(proxy, f"Bearer {password}")
            right = await _ask(proxy, _basic(user, password))
            lowercase = await _ask(proxy, _basic(user, password).replace("Basic", "basic"))
        for reply in (missing, wrong, other_scheme):
            assert reply.startswith(b"HTTP/1.1 407 ")
            assert b'Proxy-Authenticate: Basic realm="secforge"' in reply
        assert proxy.rejected_auth == 3
        # Com a credencial certa, quem decide é a política: fora do escopo, 403.
        assert right.startswith(b"HTTP/1.1 403 ")
        assert lowercase.startswith(b"HTTP/1.1 403 ")
        assert [e.allowed for e in proxy.log.events] == [False, False]

    asyncio.run(scenario())


def test_egress_proxy_without_credentials_keeps_old_behavior() -> None:
    async def scenario() -> None:
        async with EgressProxy(lab_policy_engine(), lab_scope_approval()) as proxy:
            assert proxy.address[0] == "127.0.0.1"
            reply = await _ask(proxy, None)
        assert reply.startswith(b"HTTP/1.1 403 ")
        assert proxy.rejected_auth == 0

    asyncio.run(scenario())


@pytest.mark.parametrize("path", ["secforge", "/with space", ""])
def test_server_config_rejects_bad_ws_path(path: str) -> None:
    with pytest.raises(ValueError, match="caminho"):
        ServerConfig(ws_path=path)


def test_server_command_pins_launch_options() -> None:
    pytest.importorskip("playwright")
    from secforge.adapters.browser.sidecar import server_command  # noqa: PLC0415

    command, env = server_command(ServerConfig(host="0.0.0.0", port=3001))  # noqa: S104
    assert command[1] == "-e"
    assert "launchServer" in command[2]
    assert "headless: true" in command[2]
    payload = json.loads(env["SECFORGE_BROWSER_SERVER_CONFIG"])
    assert payload["sandbox"] is True
    assert payload["proxy"] == BLACKHOLE_PROXY
    assert payload["wsPath"] == "/secforge-browser"
    assert any(a.startswith("--host-resolver-rules=MAP * ~NOTFOUND") for a in payload["args"])


def test_cli_rejects_invalid_endpoint(monkeypatch: pytest.MonkeyPatch, tmp_path: object) -> None:
    monkeypatch.setenv(ENDPOINT_ENV, "http://browser:3001/x")
    runner = CliRunner()
    result = runner.invoke(app, ["lab", "run", "--channel", "browser"])
    assert result.exit_code == 2
    assert ENDPOINT_ENV in result.output
    result = runner.invoke(app, ["serve", "--data-dir", str(tmp_path)])
    assert result.exit_code == 2


def test_cli_browser_server_rejects_bad_path() -> None:
    result = CliRunner().invoke(app, ["browser-server", "--ws-path", "nope"])
    assert result.exit_code == 2


@pytest.mark.parametrize("name", ["secforge", "app.internal", "a-1"])
def test_valid_proxy_names(name: str) -> None:
    assert valid_hostname(name)


@pytest.mark.parametrize(
    "name", ["", "*", "*.x", "Secforge", "10.0.0.1", "a b", "a,b", "-a", "a/b"]
)
def test_invalid_proxy_names(name: str) -> None:
    assert not valid_hostname(name)
    with pytest.raises(ValueError, match="host"):
        ServerConfig(proxy_hosts=(name,))
    with pytest.raises(BrowserEndpointError):
        BrowserRuntime(proxy_name=name)


def test_context_proxy_uses_the_announced_name() -> None:
    proxy = EgressProxy(lab_policy_engine(), lab_scope_approval(), credentials=("u", "p"))

    async def scenario() -> tuple[str, int]:
        async with proxy:
            runtime = BrowserRuntime(endpoint="ws://127.0.0.1:3001/x", proxy_name="secforge")
            settings = runtime.context_proxy(proxy)
            assert settings is not None
            return settings["server"], proxy.address[1]

    server, port = asyncio.run(scenario())
    assert server == f"http://secforge:{port}"


def test_proxy_name_from_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv(ENDPOINT_ENV, "ws://127.0.0.1:3001/x")
    monkeypatch.setenv(PROXY_NAME_ENV, "secforge")
    assert BrowserRuntime.from_env().proxy_name == "secforge"
    monkeypatch.setenv(PROXY_NAME_ENV, "not a host")
    with pytest.raises(BrowserEndpointError):
        BrowserRuntime.from_env()


def test_sidecar_only_unblocks_the_application_name() -> None:
    pytest.importorskip("playwright")
    args = chromium_args(("secforge",))
    rules = [a for a in args if a.startswith(HOST_RESOLVER_FLAG)]
    assert rules == [f"{HOST_RESOLVER_FLAG}MAP * ~NOTFOUND , EXCLUDE 127.0.0.1 , EXCLUDE secforge"]
    assert not any("secforge" in a for a in chromium_args(()))
