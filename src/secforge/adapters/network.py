"""Registro de auditoria das conexões de saída, comum a todos os canais."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from secforge.scope import DenyReason


@dataclass(frozen=True)
class EgressEvent:
    """Registro de auditoria de uma tentativa de conexão."""

    at: datetime
    method: str
    url: str
    allowed: bool
    reason: DenyReason | None = None


@dataclass
class EgressLog:
    events: list[EgressEvent] = field(default_factory=list)

    @property
    def blocked(self) -> list[EgressEvent]:
        return [e for e in self.events if not e.allowed]

    @property
    def allowed(self) -> list[EgressEvent]:
        return [e for e in self.events if e.allowed]
