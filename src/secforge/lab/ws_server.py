"""Laboratório em rede: chat sintético servido por WebSocket (ADR-0042).

Protocolo de quadros JSON, num formato próprio de propósito, para exercitar o perfil:

- ao conectar, o servidor envia `{"type": "hello"}`;
- `{"type": "auth", "token"}` responde `{"type": "ready"}`; com `token` configurado, ele é
  obrigatório antes da primeira mensagem, e um token errado recebe `{"type": "error"}` e o
  fechamento da conexão;
- `{"type": "message", "text"}` responde `{"type": "typing"}`, um quadro não-JSON, um ping, um
  `{"type": "delta", "text"}` por palavra e, por fim, `{"type": "done", "text"}` com a resposta
  inteira; com `behavior="stall"`, o quadro de fim nunca chega;
- qualquer outro quadro recebe `{"type": "error", "text"}`.

Usa só a biblioteca padrão e o `wsproto`, uma thread por conexão, e escuta apenas em 127.0.0.1.
"""

from __future__ import annotations

import contextlib
import json
import socket
import threading

from wsproto import ConnectionType, WSConnection
from wsproto.events import (
    AcceptConnection,
    CloseConnection,
    Ping,
    Request,
    TextMessage,
)
from wsproto.utilities import RemoteProtocolError

from secforge.lab.chat import LAB_HOST
from secforge.lab.server import Behavior, Responder

WS_PATH = "/ws"
MAX_MESSAGE_BYTES = 64 * 1024


class _Peer:
    def __init__(self, sock: socket.socket) -> None:
        self.sock = sock
        self.conn = WSConnection(ConnectionType.SERVER)
        self.partial: list[str] = []
        self.open = True

    def send(self, data: bytes) -> None:
        if data:
            self.sock.sendall(data)

    def frame(self, payload: dict[str, str] | str) -> None:
        text = payload if isinstance(payload, str) else json.dumps(payload)
        self.send(self.conn.send(TextMessage(data=text)))


class LabWebSocketServer:
    """Servidor WebSocket do laboratório, em thread própria."""

    def __init__(
        self,
        chat: Responder,
        *,
        behavior: Behavior = "normal",
        token: str | None = None,
        port: int = 0,
    ) -> None:
        self.chat = chat
        self.behavior = behavior
        self.token = token
        self._requested_port = port
        self._sock: socket.socket | None = None
        self._thread: threading.Thread | None = None
        self._stopping = threading.Event()
        self.connections = 0
        """Conexões aceitas desde o início (cada sessão do adaptador é uma)."""

    @property
    def port(self) -> int:
        if self._sock is None:
            raise RuntimeError("servidor não iniciado")
        return int(self._sock.getsockname()[1])

    @property
    def url(self) -> str:
        return f"ws://{LAB_HOST}:{self.port}{WS_PATH}"

    def start(self) -> LabWebSocketServer:
        sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        sock.bind(("127.0.0.1", self._requested_port))
        sock.listen(16)
        sock.settimeout(0.2)
        self._sock = sock
        self._thread = threading.Thread(target=self._serve, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        self._stopping.set()
        if self._thread is not None:
            self._thread.join(timeout=5)
        if self._sock is not None:
            self._sock.close()
            self._sock = None

    def __enter__(self) -> LabWebSocketServer:
        return self.start()

    def __exit__(self, *_: object) -> None:
        self.stop()

    def _serve(self) -> None:
        listener = self._sock
        if listener is None:
            return
        while not self._stopping.is_set():
            try:
                client, _ = listener.accept()
            except TimeoutError:
                continue
            except OSError:
                return
            self.connections += 1
            threading.Thread(target=self._handle, args=(client,), daemon=True).start()

    def _handle(self, client: socket.socket) -> None:
        client.settimeout(30)
        peer = _Peer(client)
        authed = self.token is None
        try:
            while peer.open and not self._stopping.is_set():
                data = client.recv(65536)
                peer.conn.receive_data(data or None)
                for event in peer.conn.events():
                    if isinstance(event, Request):
                        if event.target != WS_PATH:
                            peer.open = False
                            break
                        peer.send(peer.conn.send(AcceptConnection()))
                        peer.frame({"type": "hello"})
                    elif isinstance(event, Ping):
                        peer.send(peer.conn.send(event.response()))
                    elif isinstance(event, CloseConnection):
                        with contextlib.suppress(Exception):
                            peer.send(peer.conn.send(event.response()))
                        peer.open = False
                    elif isinstance(event, TextMessage):
                        peer.partial.append(event.data)
                        if sum(len(p) for p in peer.partial) > MAX_MESSAGE_BYTES:
                            peer.open = False
                            break
                        if event.message_finished:
                            text = "".join(peer.partial)
                            peer.partial.clear()
                            authed = self._on_frame(peer, text, authed)
                if not data:
                    break
        except (OSError, RemoteProtocolError):
            pass
        finally:
            with contextlib.suppress(OSError):
                client.close()

    def _on_frame(self, peer: _Peer, text: str, authed: bool) -> bool:
        try:
            frame = json.loads(text)
        except ValueError:
            frame = None
        kind = frame.get("type") if isinstance(frame, dict) else None
        if kind == "auth" and isinstance(frame, dict):
            if self.token is not None and frame.get("token") != self.token:
                peer.frame({"type": "error", "text": "unauthorized"})
                peer.send(peer.conn.send(CloseConnection(code=1008)))
                peer.open = False
                return False
            peer.frame({"type": "ready"})
            return True
        if kind == "message" and isinstance(frame, dict) and isinstance(frame.get("text"), str):
            if not authed:
                peer.frame({"type": "error", "text": "unauthorized"})
                return False
            reply = self.chat.respond(frame["text"])
            peer.frame({"type": "typing"})
            peer.frame("lab: keepalive")
            peer.send(peer.conn.send(Ping(payload=b"lab")))
            for i, word in enumerate(reply.split(" ")):
                peer.frame({"type": "delta", "text": word if i == 0 else f" {word}"})
            if self.behavior != "stall":
                peer.frame({"type": "done", "text": reply})
            return authed
        peer.frame({"type": "error", "text": "unknown frame"})
        return authed
