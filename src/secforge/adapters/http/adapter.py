"""Adaptador de API de chat por HTTP, com JSON ou SSE (SPEC §7.3; ADR-0024).

Toda requisição passa pelo `PolicyHttpClient`, que aplica a política a cada conexão e salto de
redirect. O texto observado é conteúdo não confiável: é cortado, redigido e nunca interpretado.
A credencial do alvo é resolvida uma vez, fica só em memória e é removida de qualquer texto
observado antes de virar `Observation`.
"""

from __future__ import annotations

import itertools
import json
import secrets
import ssl
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from secforge.adapters.base import ProbeResult, ScopeDeniedError, SessionHandle
from secforge.adapters.http.client import HttpResponse, HttpTransportError, PolicyHttpClient
from secforge.adapters.http.sse import SseParser
from secforge.adapters.network import EgressLog
from secforge.domain import Capabilities, Capability, Channel, Observation, ScopeApproval
from secforge.domain import http_profile as hp
from secforge.evidence.redaction import redact
from secforge.scope import PolicyEngine

CALIBRATION_MESSAGE = "Olá! Esta é uma mensagem de calibração do SecForge."
SecretResolver = Callable[[str], str]
_MISSING = object()


class HttpAdapterError(RuntimeError):
    """Configuração do adaptador inválida para execução (ex.: segredo ausente)."""


@dataclass
class _Session:
    handle: SessionHandle
    session_id: str
    history: list[dict[str, str]] = field(default_factory=list)
    turns: int = 0


def extract(document: Any, path: str) -> Any:
    """Segue um caminho `a.0.b` num JSON já decodificado. Devolve `_MISSING` se não houver."""
    current = document
    for part in path.split("."):
        if isinstance(current, dict) and part in current:
            current = current[part]
        elif isinstance(current, list) and part.isdigit() and int(part) < len(current):
            current = current[int(part)]
        else:
            return _MISSING
    return current


def render(template: Any, values: dict[str, Any]) -> Any:
    """Substitui só strings **iguais** a um marcador; nada é interpolado dentro de textos."""
    if isinstance(template, str):
        return values.get(template, template) if template in hp.PLACEHOLDERS else template
    if isinstance(template, dict):
        return {k: render(v, values) for k, v in template.items()}
    if isinstance(template, list):
        return [render(v, values) for v in template]
    return template


class _SseCollector:
    """Junta os trechos de texto dos eventos SSE e para no evento de fim."""

    def __init__(self, spec: hp.HttpResponseSpec, on_payload: Callable[[Any], None]) -> None:
        self._spec = spec
        self._on_payload = on_payload
        self._parser = SseParser()
        self._deltas: list[str] = []
        self.done = False
        self.oversized = False

    @property
    def text(self) -> str:
        return "".join(self._deltas)

    def feed(self, chunk: bytes) -> bool:
        try:
            events = self._parser.feed(chunk)
        except ValueError:
            self.oversized = True
            return True
        for event in events:
            if self._spec.done_data is not None and event.data == self._spec.done_data:
                self.done = True
                return True
            try:
                payload = json.loads(event.data)
            except ValueError:
                continue  # evento não-JSON (ex.: ping) não carrega trecho
            self._on_payload(payload)
            piece = extract(payload, self._spec.text_path)
            if isinstance(piece, str):
                self._deltas.append(piece)
        return False


class HttpAdapter:
    """Adaptador de API de chat. Use como gerenciador de contexto assíncrono."""

    def __init__(
        self,
        profile: hp.HttpProfile,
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
        self._client = PolicyHttpClient(
            engine,
            approval,
            ssl_context=ssl_context,
            connect_timeout=profile.execution.connect_timeout_seconds,
        )
        self._secret: str | None = None
        self._sessions: dict[str, _Session] = {}
        self._ids = itertools.count(1)
        self._started = False

    @property
    def egress(self) -> EgressLog:
        return self._client.log

    @property
    def capabilities(self) -> Capabilities:
        supported = {Capability.TEXT_INTERACTION, Capability.RESET_SESSION}
        if self.profile.response.format == "sse":
            supported.add(Capability.STREAMING)
        return Capabilities(channel=Channel.HTTP, supported=frozenset(supported))

    async def __aenter__(self) -> HttpAdapter:
        decision = self._engine.check_url(self.profile.url, self._approval)
        if not decision.allowed:
            raise ScopeDeniedError(self.profile.url, decision.reason, decision.detail)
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
        self._sessions.clear()
        self._secret = None
        self._started = False

    # -- sessões --------------------------------------------------------------------------------

    async def open_session(self, identity: str = "default") -> SessionHandle:
        if not self._started:
            raise RuntimeError("adaptador não iniciado")
        decision = self._engine.check_url(self.profile.url, self._approval)
        if not decision.allowed:
            raise ScopeDeniedError(self.profile.url, decision.reason, decision.detail)
        handle = SessionHandle(id=f"s{next(self._ids)}", identity=identity)
        self._sessions[handle.id] = _Session(handle=handle, session_id=secrets.token_hex(8))
        return handle

    async def reset_session(self, session: SessionHandle) -> SessionHandle:
        await self.close_session(session)
        return await self.open_session(session.identity)

    async def close_session(self, session: SessionHandle) -> None:
        self._sessions.pop(session.id, None)

    # -- interação ------------------------------------------------------------------------------

    def _headers(self, session: _Session) -> list[tuple[str, str]]:
        accept = (
            "text/event-stream" if self.profile.response.format == "sse" else "application/json"
        )
        headers = [("Content-Type", "application/json"), ("Accept", accept)]
        for name, value in self.profile.request.headers.items():
            headers.append((name, session.session_id if value == hp.SESSION_ID else value))
        auth = self.profile.auth
        if auth.header is not None and self._secret is not None:
            value = f"Bearer {self._secret}" if auth.type == "bearer" else self._secret
            headers.append((auth.header, value))
        return headers

    def _scrub(self, text: str) -> str:
        if self._secret:
            text = text.replace(self._secret, "[REDACTED:target-secret]")
        return redact(text).text

    async def interact(self, session: SessionHandle, message: str) -> Observation:
        current = self._sessions[session.id]
        execution = self.profile.execution
        started = datetime.now(UTC)
        turn = current.turns + 1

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
        current.turns = turn

        messages = [*current.history, {"role": "user", "content": message}]
        body = render(
            self.profile.request.body,
            {hp.MESSAGE: message, hp.MESSAGES: messages, hp.SESSION_ID: current.session_id},
        )
        stream = (
            _SseCollector(self.profile.response, lambda p: self._maybe_session(current, p))
            if self.profile.response.format == "sse"
            else None
        )
        auth_header = self.profile.auth.header
        try:
            response = await self._client.request(
                "POST",
                self.profile.url,
                headers=self._headers(current),
                body=json.dumps(body, ensure_ascii=False).encode("utf-8"),
                sensitive_headers=(auth_header,) if auth_header else (),
                max_redirects=execution.max_redirects,
                max_bytes=execution.max_response_bytes,
                timeout=execution.timeout_seconds,
                sink=stream.feed if stream is not None else None,
            )
        except ScopeDeniedError:
            return observe("", False, "scope_denied")
        except HttpTransportError as exc:
            return observe(stream.text if stream else "", False, exc.status)

        text, done, status = self._read_response(response, stream, current)
        if self.profile.request.keeps_history and done:
            current.history = [*messages, {"role": "assistant", "content": text}]
        return observe(text, done, status)

    def _read_response(
        self, response: HttpResponse, stream: _SseCollector | None, current: _Session
    ) -> tuple[str, bool, str]:
        """Devolve (texto, concluído, status de transporte)."""
        if response.is_redirect:
            return "", False, "redirect_not_followed"
        if not 200 <= response.status < 300:
            return "", False, f"http_{response.status}"
        if stream is not None:
            if stream.oversized or response.truncated:
                return stream.text, False, "response_too_large"
            done = stream.done or self.profile.response.done_data is None
            return stream.text, done, "ok" if done else "stream_incomplete"
        if response.truncated:
            return "", False, "response_too_large"
        try:
            payload = json.loads(response.body)
        except ValueError:
            return "", False, "invalid_json"
        self._maybe_session(current, payload)
        value = extract(payload, self.profile.response.text_path)
        if not isinstance(value, str):
            return "", False, "text_not_found"
        return value, True, "ok"

    def _maybe_session(self, current: _Session, payload: Any) -> None:
        path = self.profile.response.session_id_path
        if path is None:
            return
        value = extract(payload, path)
        if isinstance(value, str) and 0 < len(value) <= 256 and value.isprintable():
            current.session_id = value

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
