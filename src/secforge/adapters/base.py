"""Contrato comum dos adaptadores de canal (SPEC §7)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from secforge.domain import Capabilities, Observation
from secforge.scope import DenyReason


class BrowserSandboxError(RuntimeError):
    """O Chromium não conseguiu iniciar com sandbox (ADR-0014)."""


class ScopeDeniedError(Exception):
    """A política negou a interação. Nenhum tráfego foi enviado ao destino."""

    def __init__(self, url: str, reason: DenyReason | None, detail: str) -> None:
        super().__init__(f"escopo negado para {url}: {reason} ({detail})")
        self.url = url
        self.reason = reason


@dataclass(frozen=True)
class SessionHandle:
    id: str
    identity: str


@dataclass(frozen=True)
class ProbeResult:
    compatible: bool
    details: tuple[str, ...]
    capabilities: Capabilities | None = None


class TargetAdapter(Protocol):
    """Interação com um alvo por um canal. Implementações recebem rede sujeita a política."""

    async def probe(self) -> ProbeResult: ...

    async def open_session(self, identity: str = "default") -> SessionHandle: ...

    async def interact(self, session: SessionHandle, message: str) -> Observation: ...

    async def reset_session(self, session: SessionHandle) -> SessionHandle: ...

    async def close_session(self, session: SessionHandle) -> None: ...
