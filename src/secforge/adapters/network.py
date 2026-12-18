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


MAX_EGRESS_EVENTS = 2000
"""Eventos guardados em memória por execução. Uma página pode disparar pedidos sem fim; além
do teto só os contadores crescem (revisão do M7d, F8)."""
MAX_EGRESS_URL_CHARS = 512


@dataclass
class EgressLog:
    events: list[EgressEvent] = field(default_factory=list)
    dropped_allowed: int = 0
    dropped_blocked: int = 0

    def add(self, event: EgressEvent) -> None:
        if len(self.events) < MAX_EGRESS_EVENTS:
            url = event.url[:MAX_EGRESS_URL_CHARS]
            self.events.append(
                event
                if url == event.url
                else EgressEvent(event.at, event.method, url, event.allowed, event.reason)
            )
        elif event.allowed:
            self.dropped_allowed += 1
        else:
            self.dropped_blocked += 1

    @property
    def blocked_total(self) -> int:
        """Todas as tentativas bloqueadas, inclusive as que passaram do teto."""
        return len(self.blocked) + self.dropped_blocked

    @property
    def blocked(self) -> list[EgressEvent]:
        return [e for e in self.events if not e.allowed]

    @property
    def allowed(self) -> list[EgressEvent]:
        return [e for e in self.events if e.allowed]
