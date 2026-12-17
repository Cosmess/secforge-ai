"""Escopo do laboratório: autorização e resolvedor que nunca saem da máquina."""

from __future__ import annotations

from collections.abc import Callable
from datetime import UTC, datetime, timedelta

from secforge.domain import Environment, ScopeApproval
from secforge.lab.chat import LAB_HOST
from secforge.scope import PolicyEngine, StaticResolver

# `.test` é reservado (RFC 2606) e nunca resolve na internet; o resolvedor estático aponta para
# loopback, o que só é permitido porque a autorização do laboratório libera redes privadas.
LAB_RESOLUTION = {LAB_HOST: ["127.0.0.1"]}


def lab_scope_approval(
    now: datetime | None = None,
    hours: int = 1,
    port: int = 8080,
    hosts: tuple[str, ...] = (LAB_HOST,),
) -> ScopeApproval:
    """Autorização do laboratório: só hosts `.test` do lab, na porta informada."""
    start = now if now is not None else datetime.now(UTC)
    return ScopeApproval(
        id="lab-approval",
        target_id="lab-chat",
        owner="SecForge AI (laboratório local)",
        purpose="Validação do laboratório sintético",
        environment=Environment.LAB,
        allowed_schemes=("http",),
        allowed_hosts=hosts,
        allowed_ports=(port,),
        allow_private_networks=True,
        valid_from=start - timedelta(minutes=1),
        valid_until=start + timedelta(hours=hours),
    )


def lab_policy_engine(
    clock: Callable[[], datetime] | None = None,
    extra_resolution: dict[str, list[str]] | None = None,
) -> PolicyEngine:
    table = {**LAB_RESOLUTION, **(extra_resolution or {})}
    if clock is None:
        return PolicyEngine(resolver=StaticResolver(table))
    return PolicyEngine(resolver=StaticResolver(table), clock=clock)
