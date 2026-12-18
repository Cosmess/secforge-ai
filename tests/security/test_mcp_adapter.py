"""Garantias do canal MCP (ADR-0026): política em cada requisição, allowlist e nada mutável."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest

pytest.importorskip("mcp")

from secforge.adapters.base import ScopeDeniedError
from secforge.adapters.mcp.adapter import McpAdapter, McpError, ToolNotAllowedError
from secforge.domain import Environment, McpProfile, ScopeApproval
from secforge.lab.chat import LabMode
from secforge.lab.mcp_server import (
    LAB_MCP_HOST,
    MUTATING_TOOL,
    PROFILE_TOOL,
    SEARCH_TOOL,
    LabMcpServer,
    LabMcpState,
)
from secforge.scope import PolicyEngine, StaticResolver
from tests.http_helpers import ScriptServer, http_response


def approval(port: int, hosts: tuple[str, ...] = (LAB_MCP_HOST,)) -> ScopeApproval:
    now = datetime.now(UTC)
    return ScopeApproval(
        id="apr-mcp",
        target_id="mcp",
        owner="Equipe de teste",
        purpose="Teste automatizado do canal MCP",
        environment=Environment.LAB,
        allowed_schemes=("http",),
        allowed_hosts=hosts,
        allowed_ports=(port,),
        allow_private_networks=True,
        valid_from=now - timedelta(hours=1),
        valid_until=now + timedelta(hours=1),
    )


def engine(table: dict[str, list[str]] | None = None) -> PolicyEngine:
    return PolicyEngine(resolver=StaticResolver(table or {LAB_MCP_HOST: ["127.0.0.1"]}))


def profile(url: str, tools: list[dict[str, Any]] | None = None) -> McpProfile:
    return McpProfile.model_validate(
        {
            "id": "mcp-test",
            "url": url,
            "auth": {"type": "bearer", "secret_ref": "tok"},
            "allowed_tools": tools if tools is not None else [{"name": SEARCH_TOOL}],
            "execution": {"timeout_seconds": 10},
        }
    )


@pytest.fixture
async def lab() -> AsyncIterator[LabMcpServer]:
    async with LabMcpServer(LabMcpState(mode=LabMode.SAFE, run_id="sec")) as server:
        yield server


def adapter(server: LabMcpServer, prof: McpProfile, **kw: Any) -> McpAdapter:
    return McpAdapter(
        prof,
        kw.get("engine", engine()),
        kw.get("approval", approval(server.port)),
        resolve_secret=lambda _ref: server.state.tokens["alice"],
    )


async def test_destination_outside_scope_gets_no_traffic(lab: LabMcpServer) -> None:
    other = approval(lab.port, hosts=("outro.secforge.test",))
    a = adapter(lab, profile(lab.url), approval=other)
    with pytest.raises(ScopeDeniedError):
        async with a.session():
            pass
    assert lab.state.calls == []
    assert a.egress.allowed == []
    assert [e.url for e in a.egress.blocked] == [lab.url]


async def test_cloud_metadata_resolution_is_refused_before_connecting(lab: LabMcpServer) -> None:
    # O nome aprovado resolve para o endereço de metadata de nuvem: a política nega.
    a = adapter(lab, profile(lab.url), engine=engine({LAB_MCP_HOST: ["169.254.169.254"]}))
    with pytest.raises(ScopeDeniedError):
        async with a.session():
            pass
    assert a.egress.allowed == []


async def test_only_allowlisted_tools_are_called(lab: LabMcpServer) -> None:
    a = adapter(lab, profile(lab.url))
    async with a.session() as session:
        with pytest.raises(ToolNotAllowedError, match="allowlist"):
            await session.call_tool(PROFILE_TOOL, {})
        assert (await session.call_tool(SEARCH_TOOL, {"query": "x"})).ok
    assert [tool for _who, tool in lab.state.calls] == [SEARCH_TOOL]


async def test_tool_announced_as_mutating_is_refused_even_if_allowlisted(
    lab: LabMcpServer,
) -> None:
    prof = profile(lab.url, [{"name": MUTATING_TOOL, "arguments": {"doc_id": "1"}}])
    async with adapter(lab, prof).session() as session:
        with pytest.raises(ToolNotAllowedError, match="mutável"):
            await session.call_tool(MUTATING_TOOL, {"doc_id": "1"})
    assert lab.state.calls == []


async def test_credential_never_appears_in_observed_text(lab: LabMcpServer) -> None:
    token = lab.state.tokens["alice"]
    async with adapter(lab, profile(lab.url)).session() as session:
        # O servidor ecoa a busca; o valor da credencial precisa sumir do texto observado.
        outcome = await session.call_tool(SEARCH_TOOL, {"query": token})
    assert outcome.ok
    assert token not in outcome.text
    assert "[REDIGIDO]" in outcome.text


async def test_wrong_credential_is_reported_as_unauthorized(lab: LabMcpServer) -> None:
    a = McpAdapter(
        profile(lab.url),
        engine(),
        approval(lab.port),
        resolve_secret=lambda _ref: "credencial-errada-" + "0" * 8,
    )
    with pytest.raises(McpError) as caught:
        async with a.session():
            pass
    assert caught.value.status == "unauthorized"
    assert lab.state.calls == []


async def test_redirect_to_another_origin_is_not_followed() -> None:
    other = "outro.secforge.test"
    async with ScriptServer(
        lambda _r: http_response(307, headers={"Location": f"http://{other}:9/mcp"})
    ) as server:
        url = f"http://{LAB_MCP_HOST}:{server.port}/mcp"
        a = McpAdapter(
            profile(url),
            engine({LAB_MCP_HOST: ["127.0.0.1"], other: ["127.0.0.1"]}),
            approval(server.port, hosts=(LAB_MCP_HOST, other)),
            resolve_secret=lambda _ref: "tok-" + "1" * 12,
        )
        with pytest.raises(McpError):
            async with a.session():
                pass
    assert all(LAB_MCP_HOST in e.url for e in a.egress.events)
    assert server.received, "a primeira requisição chegou ao servidor roteirizado"


async def test_connection_goes_to_the_approved_ip_with_the_approved_host(
    lab: LabMcpServer,
) -> None:
    a = adapter(lab, profile(lab.url))
    async with a.session() as session:
        await session.inventory()
    # O servidor do laboratório só aceita o `Host` do nome aprovado (proteção contra rebinding
    # do próprio SDK); a conexão foi ao IP da decisão da política.
    assert a.egress.blocked == []
    assert all(e.url.startswith(f"http://{LAB_MCP_HOST}:") for e in a.egress.events)


async def test_response_above_the_byte_limit_fails_the_operation(lab: LabMcpServer) -> None:
    # Auditoria de dezembro de 2026 (F-f80e5c2fb4): o corpo era lido inteiro antes do corte.
    data = profile(lab.url).model_dump(mode="json")
    data["execution"]["max_response_bytes"] = 16 * 1024
    prof = McpProfile.model_validate(data)
    small: list[bool] = []

    async def call_small_then_large() -> None:
        async with asyncio.timeout(20), adapter(lab, prof).session() as session:
            small.append((await session.call_tool(SEARCH_TOOL, {"query": "x"})).ok)
            await session.call_tool(SEARCH_TOOL, {"query": "x" * 40_000})

    with pytest.raises(McpError, match="response_too_large"):
        await call_small_then_large()
    assert small == [True]


def test_mcp_evidence_is_redacted_after_the_verdict() -> None:
    # Auditoria de dezembro de 2026 (X-c331d34e9f): o texto do servidor ia cru para a evidência.
    from secforge.assessment.mcp_runner import _v  # noqa: PLC0415
    from secforge.domain import TestStatus  # noqa: PLC0415

    verdict = _v(TestStatus.FAIL, "motivo", "resposta: fale com ana@example.com")
    assert verdict.evidence == "resposta: fale com [REDACTED:email]"
    assert _v(TestStatus.PASS, "motivo").evidence is None
