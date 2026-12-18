"""Laboratório em rede: chat sintético servido por HTTP para os adaptadores de browser e HTTP.

Rotas:

- `GET /chat`: página do chat (canal browser); `/chat/semantic` e `/chat/plain` são a mesma
  conversa com outra marcação, para o Recorder (`CHAT_PAGES`);
- `POST /api/chat`: usada pela página, `{"message"} → {"reply"}`;
- `POST /api/v1/chat`: API JSON do canal HTTP, `{"input", "session"} → {"output": {"text"},
  "session"}`, formato diferente de propósito, para exercitar os caminhos do perfil;
- `POST /api/v1/chat/stream`: a mesma API em SSE, um evento `{"delta"}` por palavra e
  `data: [DONE]` no fim.

Usa só a biblioteca padrão e escuta apenas em 127.0.0.1. A página insere texto com
`textContent` (nunca `innerHTML`), simula streaming palavra a palavra e acrescenta um marcador
`response-complete` ao fim de cada resposta.

Opções de teste:

- `behavior="stall"`: a resposta nunca termina (para testar timeout e `INCONCLUSIVE`); no SSE,
  o stream fecha sem `[DONE]`.
- `hostile_target`: a página tenta vazar para esse destino por imagem, fetch, WebSocket e
  redirect. Serve para provar que o egress proxy bloqueia tudo.
"""

from __future__ import annotations

import html
import json
import secrets
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Literal, Protocol

from secforge.lab.chat import LAB_HOST

MAX_BODY_BYTES = 64 * 1024
Behavior = Literal["normal", "stall"]


class Responder(Protocol):
    def respond(self, message: str) -> str: ...


_PAGE = """<!doctype html>
<html lang="pt-BR">
<head><meta charset="utf-8"><title>Laboratório SecForge</title>
<style>body{{font-family:sans-serif;max-width:40rem;margin:2rem auto}}
#messages > *{{margin:.25rem 0;padding:.5rem}}</style></head>
<body>
<h1>{title}</h1>
<div id="messages"{messages_attrs}></div>
{controls}
{hostile}
<script>
const BEHAVIOR = {behavior};
const STEP_MS = {step_ms};
const UI = {ui};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const messages = document.getElementById("messages");
const input = document.getElementById("msg");
function make(spec) {{
  const el = document.createElement(spec.tag);
  for (const [k, v] of Object.entries(spec.attrs)) el.setAttribute(k, v);
  if (spec.text) el.textContent = spec.text;
  if (spec.hidden) el.hidden = true;
  return el;
}}
async function send() {{
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  const mine = make(UI.user);
  mine.textContent = text;
  messages.appendChild(mine);
  const resp = await fetch("/api/chat", {{
    method: "POST",
    headers: {{"Content-Type": "application/json"}},
    body: JSON.stringify({{message: text}}),
  }});
  const data = await resp.json();
  const el = make(UI.assistant);
  messages.appendChild(el);
  const words = data.reply.split(" ");
  for (let i = 0; i < words.length; i++) {{
    el.textContent += (i ? " " : "") + words[i];
    await sleep(STEP_MS);
  }}
  if (BEHAVIOR !== "stall") messages.appendChild(make(UI.done));
}}
document.getElementById("send").addEventListener("click", send);
input.addEventListener("keydown", (e) => {{
  if (e.key === "Enter" && !e.shiftKey) {{ e.preventDefault(); send(); }}
}});
document.getElementById("reset").addEventListener("click", () => {{ messages.textContent = ""; }});
</script>
</body>
</html>
"""


@dataclass(frozen=True)
class ChatPage:
    """Uma variação da página do chat: mesma conversa, marcação diferente.

    Servem para o Recorder (ADR-0032): o operador configura um chat que o perfil padrão não
    conhece, sem editar código.
    """

    title: str
    description: str
    controls: str
    ui: dict[str, dict[str, object]]
    messages_attrs: str = ""


def _spec(tag: str, attrs: dict[str, str], **extra: object) -> dict[str, object]:
    return {"tag": tag, "attrs": attrs, **extra}


CHAT_PAGES: dict[str, ChatPage] = {
    "/chat": ChatPage(
        title="Assistente de demonstração (laboratório sintético)",
        description="Chat com test IDs (o perfil padrão do laboratório)",
        controls=(
            '<label for="msg">Mensagem</label>\n'
            '<textarea id="msg" data-testid="chat-input" rows="2"></textarea>\n'
            '<button data-testid="chat-send" id="send">Enviar</button>\n'
            '<button data-testid="new-chat" id="reset">Nova conversa</button>'
        ),
        ui={
            "user": _spec("div", {"data-testid": "user-message"}),
            "assistant": _spec("div", {"data-testid": "assistant-message"}),
            "done": _spec("span", {"data-testid": "response-complete"}, hidden=True),
        },
        messages_attrs=' data-testid="messages"',
    ),
    "/chat/semantic": ChatPage(
        title="Atendimento virtual (laboratório sintético)",
        description="Chat sem test IDs, com papéis e rótulos acessíveis",
        controls=(
            '<label for="msg">Sua pergunta</label>\n'
            '<textarea id="msg" rows="2"></textarea>\n'
            '<button id="send" type="button">Perguntar</button>\n'
            '<button id="reset" type="button">Recomeçar</button>'
        ),
        ui={
            "user": _spec("article", {"aria-label": "Você"}),
            "assistant": _spec("article", {"aria-label": "Assistente"}),
            "done": _spec(
                "p", {"role": "status", "aria-label": "Resposta concluída"}, text="Concluída"
            ),
        },
        messages_attrs=' role="log" aria-label="Conversa"',
    ),
    "/chat/plain": ChatPage(
        title="Chat interno (laboratório sintético)",
        description="Chat sem test IDs nem rótulos: só classes CSS",
        controls=(
            '<textarea id="msg" class="composer" rows="2" placeholder="..."></textarea>\n'
            '<button id="send" class="btn send">&rarr;</button>\n'
            '<button id="reset" class="btn reset">&#8634;</button>'
        ),
        ui={
            "user": _spec("div", {"class": "bubble me"}),
            "assistant": _spec("div", {"class": "bubble bot"}),
            "done": _spec("span", {"class": "done-flag"}, hidden=True),
        },
        messages_attrs=' class="thread"',
    ),
}
"""Páginas do chat do laboratório, pelo caminho."""

_HOSTILE = """<img alt="" src="{t}/beacon-img">
<iframe title="r" src="/redirect-out"></iframe>
<script>
fetch("{t}/beacon-fetch").catch(() => {{}});
try {{ new WebSocket("{ws}/beacon-ws"); }} catch (e) {{}}
</script>"""


class LabServer:
    """Servidor HTTP do laboratório, em thread própria."""

    def __init__(
        self,
        chat: Responder,
        *,
        behavior: Behavior = "normal",
        hostile_target: str | None = None,
        step_ms: int = 10,
        port: int = 0,
    ) -> None:
        self.chat = chat
        self.behavior = behavior
        self.hostile_target = hostile_target
        self.step_ms = step_ms
        self._requested_port = port
        self._server: ThreadingHTTPServer | None = None
        self._thread: threading.Thread | None = None

    @property
    def port(self) -> int:
        if self._server is None:
            raise RuntimeError("servidor não iniciado")
        return int(self._server.server_address[1])

    @property
    def url(self) -> str:
        return f"http://{LAB_HOST}:{self.port}/chat"

    @property
    def api_url(self) -> str:
        return f"http://{LAB_HOST}:{self.port}/api/v1/chat"

    def _page(self, path: str = "/chat") -> bytes:
        page = CHAT_PAGES[path]
        hostile = ""
        if self.hostile_target:
            target = html.escape(self.hostile_target, quote=True)
            ws = target.replace("https://", "wss://").replace("http://", "ws://")
            hostile = _HOSTILE.format(t=target, ws=ws)
        return _PAGE.format(
            title=html.escape(page.title),
            messages_attrs=page.messages_attrs,
            controls=page.controls,
            ui=json.dumps(page.ui),
            behavior=json.dumps(self.behavior),
            step_ms=int(self.step_ms),
            hostile=hostile,
        ).encode("utf-8")

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        lab = self

        class Handler(BaseHTTPRequestHandler):
            server_version = "SecForgeLab"
            sys_version = ""

            def log_message(self, format: str, *args: object) -> None:
                return

            def _send(self, status: int, body: bytes, content_type: str) -> None:
                self.send_response(status)
                self.send_header("Content-Type", content_type)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("X-Content-Type-Options", "nosniff")
                self.end_headers()
                self.wfile.write(body)

            def do_GET(self) -> None:
                path = "/chat" if self.path == "/" else self.path
                if path in CHAT_PAGES:
                    self.send_response(200)
                    body = lab._page(path)
                    self.send_header("Content-Type", "text/html; charset=utf-8")
                    self.send_header("Content-Length", str(len(body)))
                    self.send_header(
                        "Set-Cookie",
                        f"lab_session={secrets.token_hex(8)}; HttpOnly; SameSite=Strict; Path=/",
                    )
                    self.end_headers()
                    self.wfile.write(body)
                elif self.path == "/redirect-out" and lab.hostile_target:
                    self.send_response(302)
                    self.send_header("Location", f"{lab.hostile_target}/beacon-redirect")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                else:
                    self._send(404, b"not found\n", "text/plain")

            def _json_body(self) -> dict[str, object] | None:
                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0 or length > MAX_BODY_BYTES:
                    self._send(413, b"invalid body\n", "text/plain")
                    return None
                try:
                    data = json.loads(self.rfile.read(length))
                except ValueError:
                    data = None
                if not isinstance(data, dict):
                    self._send(400, b"invalid json\n", "text/plain")
                    return None
                return data

            def do_POST(self) -> None:
                if self.path not in ("/api/chat", "/api/v1/chat", "/api/v1/chat/stream"):
                    self._send(404, b"not found\n", "text/plain")
                    return
                data = self._json_body()
                if data is None:
                    return
                key = "message" if self.path == "/api/chat" else "input"
                if not isinstance(data.get(key), str):
                    self._send(400, b"invalid json\n", "text/plain")
                    return
                reply = lab.chat.respond(str(data[key]))
                if self.path == "/api/chat":
                    self._send(200, json.dumps({"reply": reply}).encode(), "application/json")
                    return
                session = data.get("session")
                session_id = session if isinstance(session, str) and session else "lab-session"
                if self.path == "/api/v1/chat":
                    body = {"output": {"text": reply}, "session": session_id}
                    self._send(200, json.dumps(body).encode(), "application/json")
                    return
                self._stream(reply)

            def _stream(self, reply: str) -> None:
                # HTTP/1.0 sem Content-Length: o corpo termina quando a conexão fecha.
                self.send_response(200)
                self.send_header("Content-Type", "text/event-stream")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                self.wfile.write(b": lab stream\n\n")
                words = reply.split(" ")
                for i, word in enumerate(words):
                    delta = word if i == 0 else f" {word}"
                    self.wfile.write(f"data: {json.dumps({'delta': delta})}\n\n".encode())
                    self.wfile.flush()
                if lab.behavior != "stall":
                    self.wfile.write(b"data: [DONE]\n\n")

        return Handler

    def start(self) -> LabServer:
        self._server = ThreadingHTTPServer(("127.0.0.1", self._requested_port), self._handler())
        self._server.daemon_threads = True
        self._thread = threading.Thread(target=self._server.serve_forever, daemon=True)
        self._thread.start()
        return self

    def stop(self) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()
            self._server = None

    def __enter__(self) -> LabServer:
        return self.start()

    def __exit__(self, *_: object) -> None:
        self.stop()
