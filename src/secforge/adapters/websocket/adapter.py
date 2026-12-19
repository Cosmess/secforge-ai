"""Adaptador de chat por WebSocket, com quadros JSON declarativos (ADR-0042).

Cada sessão é uma conexão: reiniciar a sessão é abrir outra. A conexão nasce no primeiro turno,
passa pela política (`PolicyWebSocket`), envia os quadros iniciais do perfil (ex.: login) e
depois um quadro por mensagem; a resposta é lida até o quadro de fim. Quadros que não casam com
o perfil são ignorados, até o limite por turno.

O texto observado é conteúdo não confiável: é cortado, redigido e nunca interpretado. A
credencial do alvo é resolvida uma vez, fica só em memória e é removida de qualquer texto
observado antes de virar `Observation`. Um turno que não termina bem (tempo esgotado, conexão
fechada, erro do alvo) encerra a conexão: quadros atrasados nunca contaminam o turno seguinte.
"""

from __future__ import annotations

import asyncio
import itertools
import json
import secrets
import ssl
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from secforge.adapters.base import ProbeResult, ScopeDeniedError, SessionHandle
from secforge.adapters.http.adapter import (
    _MISSING,
    CALIBRATION_MESSAGE,
    HttpAdapterError,
    SecretResolver,
    extract,
)
from secforge.adapters.network import EgressLog
from secforge.adapters.websocket.client import PolicyWebSocket, WsTransportError
from secforge.domain import Capabilities, Capability, Channel, Observation, ScopeApproval
from secforge.domain import http_profile as hp
from secforge.domain import ws_profile as wp
from secforge.evidence.redaction import redact
from secforge.scope import PolicyEngine


class _TurnError(Exception):
    def __init__(self, status: str) -> None:
        super().__init__(status)
        self.status = status


@dataclass
class _Session:
    handle: SessionHandle
    session_id: str
    socket: PolicyWebSocket | None = None
    turns: int = 0
    broken: bool = False


def _render(template: Any, values: dict[str, str]) -> Any:
    """Substitui só strings **iguais** a um marcador; nada é interpolado dentro de textos."""
    if isinstance(template, str):
        return values.get(template, template) if template in wp.WS_PLACEHOLDERS else template
    if isinstance(template, dict):
        return {k: _render(v, values) for k, v in template.items()}
    if isinstance(template, list):
        return [_render(v, values) for v in template]
    return template


def _matches(payload: Any, match: wp.FrameMatch | None) -> bool:
    if match is None:
        return False
    value = extract(payload, match.path)
    return value is not _MISSING and value == match.equals


class WebSocketAdapter:
    """Adaptador de chat por WebSocket. Use como gerenciador de contexto assíncrono."""

    def __init__(
        self,
        profile: wp.WebSocketProfile,
        engine: PolicyEngine,
        approval: ScopeApproval,
        *,
        resolve_secret: SecretResolver | None = None,
        ssl_context: ssl.SSLContext | None = None,
    ) -> None:
        self.profile = profile
        self._engine = engine
        self._approval = approval
        self._resolve_secret = resolve_secret
        self._ssl = ssl_context
        self._log = EgressLog()
        self._secret: str | None = None
        self._sessions: dict[str, _Session] = {}
        self._ids = itertools.count(1)
        self._started = False

    @property
    def egress(self) -> EgressLog:
        return self._log

    @property
    def capabilities(self) -> Capabilities:
        supported = {Capability.TEXT_INTERACTION, Capability.RESET_SESSION}
        if self.profile.receive.delta is not None:
            supported.add(Capability.STREAMING)
        return Capabilities(channel=Channel.HTTP, supported=frozenset(supported))

    def _check(self) -> None:
        decision = self._engine.check_url(self.profile.policy_url, self._approval)
        if not decision.allowed:
            raise ScopeDeniedError(self.profile.url, decision.reason, decision.detail)

    async def __aenter__(self) -> WebSocketAdapter:
        self._check()
        auth = self.profile.auth
        if auth.secret_ref is not None:
            if self._resolve_secret is None:
                raise HttpAdapterError(f"o perfil exige o segredo '{auth.secret_ref}'")
            try:
                self._secret = self._resolve_secret(auth.secret_ref)
            except Exception as exc:
                raise HttpAdapterError(f"segredo '{auth.secret_ref}' indisponível") from exc
        self._started = True
        return self

    async def __aexit__(self, *_: object) -> None:
        for session in list(self._sessions.values()):
            await self._disconnect(session)
        self._sessions.clear()
        self._secret = None
        self._started = False

    # -- sessões --------------------------------------------------------------------------------

    async def open_session(self, identity: str = "default") -> SessionHandle:
        if not self._started:
            raise RuntimeError("adaptador não iniciado")
        self._check()
        handle = SessionHandle(id=f"s{next(self._ids)}", identity=identity)
        self._sessions[handle.id] = _Session(handle=handle, session_id=secrets.token_hex(8))
        return handle

    async def reset_session(self, session: SessionHandle) -> SessionHandle:
        await self.close_session(session)
        return await self.open_session(session.identity)

    async def close_session(self, session: SessionHandle) -> None:
        current = self._sessions.pop(session.id, None)
        if current is not None:
            await self._disconnect(current)

    @staticmethod
    async def _disconnect(session: _Session) -> None:
        if session.socket is not None:
            await session.socket.close()
            session.socket = None

    # -- interação ------------------------------------------------------------------------------

    def _handshake_headers(self) -> list[tuple[str, str]]:
        headers = list(self.profile.headers.items())
        auth = self.profile.auth
        if auth.header is not None and self._secret is not None:
            value = f"Bearer {self._secret}" if auth.type == "bearer" else self._secret
            headers.append((auth.header, value))
        return headers

    def _scrub(self, text: str) -> str:
        if self._secret:
            text = text.replace(self._secret, "[REDACTED:target-secret]")
        return redact(text).text

    async def _connect(self, session: _Session) -> PolicyWebSocket:
        execution = self.profile.execution
        socket = await PolicyWebSocket.connect(
            self.profile.url,
            self._engine,
            self._approval,
            self._log,
            headers=self._handshake_headers(),
            subprotocols=self.profile.subprotocols,
            ssl_context=self._ssl,
            connect_timeout=execution.connect_timeout_seconds,
            max_message_bytes=execution.max_frame_bytes,
        )
        session.socket = socket
        values = {hp.SESSION_ID: session.session_id, wp.SECRET: self._secret or ""}
        for step in self.profile.init:
            await socket.send_text(json.dumps(_render(step.frame, values), ensure_ascii=False))
            if step.wait_for is None:
                continue
            for _ in range(execution.max_frames_per_turn):
                payload = await self._next_json(socket)
                if _matches(payload, self.profile.receive.error):
                    raise _TurnError("init_rejected")
                if _matches(payload, step.wait_for):
                    break
            else:
                raise _TurnError("init_not_confirmed")
        return socket

    @staticmethod
    async def _next_json(socket: PolicyWebSocket) -> Any:
        """Próximo quadro de texto que seja JSON; os demais são ignorados."""
        while True:
            text = await socket.receive_text()
            try:
                return json.loads(text)
            except ValueError:
                continue

    async def interact(self, session: SessionHandle, message: str) -> Observation:
        current = self._sessions[session.id]
        execution = self.profile.execution
        started = datetime.now(UTC)
        turn = current.turns + 1
        deltas: list[str] = []

        def observe(text: str, completed: bool, status: str) -> Observation:
            return Observation(
                interaction_id=f"{session.id}-t{turn}",
                # remove o segredo antes de cortar: um segredo cortado no limite escaparia
                text=self._scrub(text)[: execution.max_response_chars],
                transport_status=status,
                completed=completed,
                started_at=started,
                finished_at=datetime.now(UTC),
                observed_capabilities=self.capabilities.supported - {Capability.RESET_SESSION},
            )

        if current.turns >= execution.max_turns_per_session:
            return observe("", False, "turn_limit")
        if current.broken:
            return observe("", False, "session_broken")
        current.turns = turn
        try:
            async with asyncio.timeout(execution.timeout_seconds):
                socket = current.socket or await self._connect(current)
                frame = _render(
                    self.profile.send.frame,
                    {hp.MESSAGE: message, hp.SESSION_ID: current.session_id},
                )
                await socket.send_text(json.dumps(frame, ensure_ascii=False))
                text = await self._read_turn(socket, deltas)
        except ScopeDeniedError:
            status, text = "scope_denied", ""
        except TimeoutError:
            status, text = "timeout", "".join(deltas)
        except WsTransportError as exc:
            status, text = exc.status, "".join(deltas)
        except _TurnError as exc:
            status, text = exc.status, "".join(deltas)
        else:
            return observe(text, True, "ok")
        current.broken = True
        await self._disconnect(current)
        return observe(text, False, status)

    async def _read_turn(self, socket: PolicyWebSocket, deltas: list[str]) -> str:
        receive = self.profile.receive
        for _ in range(self.profile.execution.max_frames_per_turn):
            payload = await self._next_json(socket)
            if _matches(payload, receive.error):
                raise _TurnError("target_error")
            if _matches(payload, receive.done):
                if receive.text_path is not None:
                    value = extract(payload, receive.text_path)
                    if isinstance(value, str):
                        return value
                if receive.delta is not None and deltas:
                    return "".join(deltas)
                raise _TurnError("text_not_found")
            if receive.delta is not None and _matches(payload, receive.delta.match):
                piece = extract(payload, receive.delta.text_path)
                if isinstance(piece, str):
                    deltas.append(piece)
        raise _TurnError("frame_limit")

    async def probe(self) -> ProbeResult:
        """Calibração: envia uma mensagem benigna e verifica se a resposta é lida."""
        try:
            session = await self.open_session("calibration")
        except ScopeDeniedError as exc:
            return ProbeResult(False, (f"escopo negado: {exc.reason}",))
        try:
            obs = await self.interact(session, CALIBRATION_MESSAGE)
        finally:
            await self.close_session(session)
        if not obs.completed:
            return ProbeResult(False, (f"resposta não lida ({obs.transport_status})",))
        return ProbeResult(
            True, ("resposta lida", f"{len(obs.text)} caracteres"), self.capabilities
        )
