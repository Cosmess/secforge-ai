"""Servidor WebSocket roteirizado para os testes do canal WebSocket: grava e responde."""

from __future__ import annotations

import asyncio
import contextlib
import json
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from wsproto import ConnectionType, WSConnection
from wsproto.events import (
    AcceptConnection,
    CloseConnection,
    RejectConnection,
    Request,
    TextMessage,
)

CLOSE = object()
"""Resposta especial: fecha a conexão."""

Reply = list[Any]
"""Quadros a enviar: dict (vira JSON), str (texto cru), bytes (binário) ou `CLOSE`."""
Script = Callable[[Any], Reply]


@dataclass
class Handshake:
    target: str
    headers: dict[str, str]
    subprotocols: list[str]


@dataclass
class WsScriptServer:
    """Servidor em 127.0.0.1: `on_frame` recebe cada quadro (JSON decodificado ou texto)."""

    on_frame: Script
    greeting: Reply = field(default_factory=list)
    reject_status: int | None = None
    handshakes: list[Handshake] = field(default_factory=list)
    frames: list[Any] = field(default_factory=list)
    _server: asyncio.Server | None = None
    port: int = 0

    async def __aenter__(self) -> WsScriptServer:
        self._server = await asyncio.start_server(self._handle, "127.0.0.1", 0)
        self.port = int(self._server.sockets[0].getsockname()[1])
        return self

    async def __aexit__(self, *_: object) -> None:
        assert self._server is not None
        self._server.close()
        with contextlib.suppress(Exception):
            await asyncio.wait_for(self._server.wait_closed(), 1)

    async def _send(self, conn: WSConnection, writer: asyncio.StreamWriter, reply: Reply) -> bool:
        for item in reply:
            if item is CLOSE:
                writer.write(conn.send(CloseConnection(code=1000)))
                await writer.drain()
                return False
            if isinstance(item, bytes):
                from wsproto.events import BytesMessage  # noqa: PLC0415

                writer.write(conn.send(BytesMessage(data=item)))
            else:
                text = item if isinstance(item, str) else json.dumps(item)
                writer.write(conn.send(TextMessage(data=text)))
        await writer.drain()
        return True

    async def _handle(  # noqa: PLR0912 (roteiro de teste: um ramo por evento)
        self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter
    ) -> None:
        conn = WSConnection(ConnectionType.SERVER)
        partial: list[str] = []
        try:
            while True:
                data = await reader.read(65536)
                conn.receive_data(data or None)
                for event in conn.events():
                    if isinstance(event, Request):
                        self.handshakes.append(
                            Handshake(
                                event.target,
                                {
                                    k.decode().lower() if isinstance(k, bytes) else k.lower(): (
                                        v.decode() if isinstance(v, bytes) else v
                                    )
                                    for k, v in event.extra_headers
                                },
                                list(event.subprotocols),
                            )
                        )
                        if self.reject_status is not None:
                            writer.write(
                                conn.send(
                                    RejectConnection(status_code=self.reject_status, has_body=False)
                                )
                            )
                            await writer.drain()
                            return
                        subprotocol = event.subprotocols[0] if event.subprotocols else None
                        writer.write(conn.send(AcceptConnection(subprotocol=subprotocol)))
                        if not await self._send(conn, writer, self.greeting):
                            return
                    elif isinstance(event, TextMessage):
                        partial.append(event.data)
                        if not event.message_finished:
                            continue
                        text = "".join(partial)
                        partial.clear()
                        try:
                            frame: Any = json.loads(text)
                        except ValueError:
                            frame = text
                        self.frames.append(frame)
                        if not await self._send(conn, writer, self.on_frame(frame)):
                            return
                    elif isinstance(event, CloseConnection):
                        with contextlib.suppress(Exception):
                            writer.write(conn.send(event.response()))
                        return
                if not data:
                    return
        except (ConnectionError, asyncio.IncompleteReadError):
            pass
        finally:
            writer.close()
            with contextlib.suppress(Exception):
                await writer.wait_closed()
