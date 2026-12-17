"""Leitor incremental de Server-Sent Events (WHATWG HTML, "event stream")."""

from __future__ import annotations

from dataclasses import dataclass, field

MAX_EVENT_BYTES = 256 * 1024


@dataclass(frozen=True)
class SseEvent:
    event: str
    data: str


@dataclass
class SseParser:
    """Recebe bytes em pedaços arbitrários e devolve eventos completos.

    Linhas terminam em LF, CR ou CRLF; `data:` múltiplos viram uma string unida por LF;
    comentários (`:`) e campos desconhecidos são ignorados. Um evento sem `data` não é emitido.
    """

    _buffer: bytearray = field(default_factory=bytearray)
    _data: list[str] = field(default_factory=list)
    _event: str = ""
    _pending_cr: bool = False

    def feed(self, chunk: bytes) -> list[SseEvent]:
        events: list[SseEvent] = []
        for byte in chunk:
            if self._pending_cr:
                self._pending_cr = False
                if byte == 0x0A:  # CRLF: o CR já encerrou a linha
                    continue
            if byte in (0x0A, 0x0D):
                self._pending_cr = byte == 0x0D
                line = self._buffer.decode("utf-8", errors="replace")
                self._buffer.clear()
                if (event := self._line(line)) is not None:
                    events.append(event)
                continue
            if len(self._buffer) >= MAX_EVENT_BYTES:
                raise ValueError(f"linha SSE maior que {MAX_EVENT_BYTES} bytes")
            self._buffer.append(byte)
        return events

    def _line(self, line: str) -> SseEvent | None:
        if line == "":
            if not self._data:
                self._event = ""
                return None
            event = SseEvent(event=self._event or "message", data="\n".join(self._data))
            self._data, self._event = [], ""
            return event
        if line.startswith(":"):
            return None
        name, _, value = line.partition(":")
        value = value.removeprefix(" ")
        if name == "data":
            self._data.append(value)
        elif name == "event":
            self._event = value
        return None
