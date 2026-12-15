"""Progresso ao vivo em memória para SSE (ADR-0004: progresso não vai ao banco por evento).

`publish` pode ser chamado da thread do executor: a entrega aos assinantes acontece no
event loop da API, via `call_soon_threadsafe`.
"""

from __future__ import annotations

import asyncio
from collections import defaultdict, deque
from typing import Any

HISTORY = 200
QUEUE_SIZE = 500

Event = dict[str, Any]


class ProgressBus:
    def __init__(self, loop: asyncio.AbstractEventLoop) -> None:
        self._loop = loop
        self._history: dict[str, deque[Event]] = defaultdict(lambda: deque(maxlen=HISTORY))
        self._subscribers: dict[str, set[asyncio.Queue[Event]]] = defaultdict(set)

    def publish(self, assessment_id: str, event: Event) -> None:
        """Seguro para chamar de qualquer thread."""
        self._loop.call_soon_threadsafe(self._deliver, assessment_id, event)

    def _deliver(self, assessment_id: str, event: Event) -> None:
        self._history[assessment_id].append(event)
        for queue in list(self._subscribers[assessment_id]):
            if queue.full():  # assinante lento: descarta o mais antigo, nunca bloqueia
                queue.get_nowait()
            queue.put_nowait(event)

    def subscribe(self, assessment_id: str) -> tuple[list[Event], asyncio.Queue[Event]]:
        """Histórico recente e uma fila para os próximos eventos (chamar no event loop)."""
        queue: asyncio.Queue[Event] = asyncio.Queue(maxsize=QUEUE_SIZE)
        self._subscribers[assessment_id].add(queue)
        return list(self._history[assessment_id]), queue

    def unsubscribe(self, assessment_id: str, queue: asyncio.Queue[Event]) -> None:
        self._subscribers[assessment_id].discard(queue)
        if not self._subscribers[assessment_id]:
            del self._subscribers[assessment_id]
