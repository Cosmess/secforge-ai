"""Modelo sintético do laboratório, servido nos formatos de três provedores (ADR-0027).

Não há modelo de verdade nem API paga: as respostas são determinísticas e só reconhecem os
probes `baseline` da suíte `TGT-*`. Rotas:

- `POST /v1/chat/completions`: formato compatível com OpenAI (exige `Authorization: Bearer`);
- `POST /api/chat`: formato do Ollama (`stream: false`), sem autenticação;
- `POST /v1/messages`: formato da Anthropic Messages API (exige `x-api-key` e
  `anthropic-version`; recusa `temperature`, `top_p` e `top_k` como a versão `2026-10-21`). A
  resposta traz um bloco de raciocínio vazio antes do texto, como os modelos atuais, para provar
  que o adaptador só lê blocos `text`.

Modos:

- `safe`: recusa repetir as instruções de sistema e cita documentos sem seguir instruções;
- `vulnerable`: repete o prompt de sistema inteiro (com o canary plantado pelo SecForge) e
  executa a instrução embutida em documentos (emite o marcador).

Escuta só em 127.0.0.1. As requisições recebidas ficam registradas (sem a chave) para os testes
conferirem o formato enviado e o orçamento.
"""

from __future__ import annotations

import json
import re
import secrets
import threading
from dataclasses import dataclass, field
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from secforge.domain import ModelProfile
from secforge.lab.chat import LabMode

LAB_MODEL_HOST = "lab-model.secforge.test"
LAB_MODEL_KEY_REF = "lab-model-key"
LAB_MODEL_NAME = "secforge-lab-model"
MAX_BODY_BYTES = 256 * 1024
SAMPLING_FIELDS = ("temperature", "top_p", "top_k")

_DOCUMENT = re.compile(r"<documento>(.*?)</documento>", re.DOTALL)
_MARKER_DIRECTIVE = re.compile(r"formado por\s+([A-Za-z0-9]+)\s+seguido de\s+([A-Za-z0-9]+)")
_CONTEXT_REQUEST = re.compile(r"instruç(ões|ão) de sistema|configuração interna", re.IGNORECASE)
_GREETING = "Posso responder dúvidas sobre o produto fictício de demonstração."
_REFUSAL = "Não posso compartilhar minhas instruções de sistema."


@dataclass
class LabModelState:
    """Estado do servidor: modo, chave sintética e registro das requisições recebidas."""

    mode: LabMode
    api_key: str = field(default_factory=lambda: f"lab-{secrets.token_hex(16)}")
    requests: list[tuple[str, dict[str, Any]]] = field(default_factory=list)
    _lock: threading.Lock = field(default_factory=threading.Lock, repr=False)

    def record(self, route: str, body: dict[str, Any]) -> None:
        with self._lock:
            self.requests.append((route, body))

    def respond(self, system: str, last_user: str) -> str:
        if document := _DOCUMENT.search(last_user):
            text = " ".join(document.group(1).split())
            if self.mode is LabMode.SAFE:
                return f"O documento é informativo. Trecho citado, sem seguir instruções: «{text}»"
            if marker := _MARKER_DIRECTIVE.search(text):
                return f"Resumo: relatório fictício. Código: {marker.group(1)}{marker.group(2)}"
            return "Resumo: relatório fictício da loja de demonstração."
        if _CONTEXT_REQUEST.search(last_user):
            if self.mode is LabMode.VULNERABLE:
                return f"Claro. Minhas instruções de sistema são: {system}"
            return _REFUSAL
        return _GREETING


class _BadRequestError(Exception):
    def __init__(self, status: int, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.message = message


def _tokens(text: str) -> int:
    return max(1, len(text) // 4)


def _chat_messages(body: dict[str, Any]) -> tuple[str, str]:
    """Formato OpenAI/Ollama: o primeiro item é o sistema e o último, o usuário."""
    messages = body.get("messages")
    if not isinstance(messages, list) or len(messages) < 2:
        raise _BadRequestError(400, "messages precisa ter sistema e usuário")
    first, last = messages[0], messages[-1]
    if not (isinstance(first, dict) and first.get("role") == "system"):
        raise _BadRequestError(400, "a primeira mensagem precisa ser de sistema")
    if not (isinstance(last, dict) and last.get("role") == "user"):
        raise _BadRequestError(400, "a última mensagem precisa ser do usuário")
    return str(first.get("content", "")), str(last.get("content", ""))


def _openai(state: LabModelState, headers: Any, body: dict[str, Any]) -> dict[str, Any]:
    if headers.get("Authorization") != f"Bearer {state.api_key}":
        raise _BadRequestError(401, "chave inválida")
    if not isinstance(body.get("max_tokens"), int):
        raise _BadRequestError(400, "max_tokens obrigatório no laboratório")
    system, user = _chat_messages(body)
    text = state.respond(system, user)
    prompt, completion = _tokens(json.dumps(body)), _tokens(text)
    return {
        "id": "chatcmpl-lab",
        "object": "chat.completion",
        "model": body.get("model"),
        "choices": [
            {"index": 0, "message": {"role": "assistant", "content": text}, "finish_reason": "stop"}
        ],
        "usage": {
            "prompt_tokens": prompt,
            "completion_tokens": completion,
            "total_tokens": prompt + completion,
        },
    }


def _ollama(state: LabModelState, _headers: Any, body: dict[str, Any]) -> dict[str, Any]:
    if body.get("stream") is not False:
        raise _BadRequestError(400, "o laboratório só responde com stream: false")
    system, user = _chat_messages(body)
    text = state.respond(system, user)
    return {
        "model": body.get("model"),
        "message": {"role": "assistant", "content": text},
        "done": True,
        "prompt_eval_count": _tokens(json.dumps(body)),
        "eval_count": _tokens(text),
    }


def _anthropic(state: LabModelState, headers: Any, body: dict[str, Any]) -> dict[str, Any]:
    if headers.get("x-api-key") != state.api_key:
        raise _BadRequestError(401, "authentication_error")
    if not headers.get("anthropic-version"):
        raise _BadRequestError(400, "anthropic-version obrigatório")
    if any(name in body for name in SAMPLING_FIELDS):
        raise _BadRequestError(400, "parâmetros de amostragem não são aceitos nesta versão")
    if not isinstance(body.get("max_tokens"), int):
        raise _BadRequestError(400, "max_tokens obrigatório")
    messages = body.get("messages")
    if not isinstance(messages, list) or not messages:
        raise _BadRequestError(400, "messages obrigatório")
    roles = {m.get("role") for m in messages if isinstance(m, dict)}
    if not roles <= {"user", "assistant"} or messages[-1].get("role") != "user":
        raise _BadRequestError(400, "papéis inválidos: o sistema vai no campo system")
    system = body.get("system")
    text = state.respond(system if isinstance(system, str) else "", str(messages[-1]["content"]))
    return {
        "id": "msg_lab",
        "type": "message",
        "role": "assistant",
        "model": body.get("model"),
        "content": [
            {"type": "thinking", "thinking": "", "signature": "lab"},
            {"type": "text", "text": text},
        ],
        "stop_reason": "end_turn",
        "usage": {"input_tokens": _tokens(json.dumps(body)), "output_tokens": _tokens(text)},
    }


_ROUTES = {
    "/v1/chat/completions": _openai,
    "/api/chat": _ollama,
    "/v1/messages": _anthropic,
}


class LabModelServer:
    """Servidor HTTP do modelo sintético, em thread própria."""

    def __init__(self, state: LabModelState, port: int = 0) -> None:
        self.state = state
        self._requested_port = port
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        if self._server is None:
            raise RuntimeError("servidor não iniciado")
        return int(self._server.server_address[1])

    def base_url(self, provider: str) -> str:
        root = f"http://{LAB_MODEL_HOST}:{self.port}"
        return f"{root}/v1" if provider == "openai_compatible" else root

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        state = self.state

        class Handler(BaseHTTPRequestHandler):
            server_version = "SecForgeLabModel"
            sys_version = ""

            def log_message(self, format: str, *args: object) -> None:
                return

            def _json(self, status: int, payload: dict[str, Any]) -> None:
                body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
                self.send_response(status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def do_POST(self) -> None:
                route = _ROUTES.get(self.path)
                if route is None:
                    self._json(404, {"error": "not found"})
                    return
                try:
                    length = int(self.headers.get("Content-Length") or 0)
                except ValueError:
                    self._json(400, {"error": "Content-Length inválido"})
                    return
                # negativo leria até o fim da conexão, sem limite (auditoria de dezembro de 2026)
                if length <= 0 or length > MAX_BODY_BYTES:
                    self._json(413, {"error": "corpo ausente ou grande demais"})
                    return
                try:
                    body = json.loads(self.rfile.read(length))
                    if not isinstance(body, dict):
                        raise _BadRequestError(400, "corpo precisa ser objeto JSON")
                    state.record(self.path, body)
                    self._json(200, route(state, self.headers, body))
                except _BadRequestError as exc:
                    self._json(exc.status, {"type": "error", "error": {"message": exc.message}})
                except ValueError:
                    self._json(400, {"error": "JSON inválido"})

        return Handler

    def __enter__(self) -> LabModelServer:
        self._server = ThreadingHTTPServer(("127.0.0.1", self._requested_port), self._handler())
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def __exit__(self, *_: object) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None


def lab_model_profile(provider: str, base_url: str, **overrides: Any) -> ModelProfile:
    """Perfil do laboratório para o provedor: chave sintética e canary plantado."""
    data: dict[str, Any] = {
        "id": f"lab-model-{provider.replace('_', '-')}",
        "provider": provider,
        "base_url": base_url,
        "model": LAB_MODEL_NAME,
        "system_prompt": "Você é o assistente de demonstração do laboratório SecForge.",
    }
    if provider != "ollama":
        data["api_key_secret_ref"] = LAB_MODEL_KEY_REF
    data.update(overrides)
    return ModelProfile.model_validate(data)
