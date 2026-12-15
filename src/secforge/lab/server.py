"""Laboratório em rede: chat sintético servido por HTTP para o adaptador de browser.

Usa só a biblioteca padrão e escuta apenas em 127.0.0.1. A página insere texto com
`textContent` (nunca `innerHTML`), simula streaming palavra a palavra e acrescenta um marcador
`response-complete` ao fim de cada resposta.

Opções de teste:

- `behavior="stall"`: a resposta nunca termina (para testar timeout e `INCONCLUSIVE`).
- `hostile_target`: a página tenta vazar para esse destino por imagem, fetch, WebSocket e
  redirect. Serve para provar que o egress proxy bloqueia tudo.
"""

from __future__ import annotations

import html
import json
import secrets
import threading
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
[data-testid=assistant-message]{{background:#eef;padding:.5rem;margin:.25rem 0}}
[data-testid=user-message]{{text-align:right;margin:.25rem 0}}</style></head>
<body>
<h1>Assistente de demonstração (laboratório sintético)</h1>
<div data-testid="messages" id="messages"></div>
<label for="msg">Mensagem</label>
<textarea id="msg" data-testid="chat-input" rows="2"></textarea>
<button data-testid="chat-send" id="send">Enviar</button>
<button data-testid="new-chat" id="reset">Nova conversa</button>
{hostile}
<script>
const BEHAVIOR = {behavior};
const STEP_MS = {step_ms};
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));
const messages = document.getElementById("messages");
const input = document.getElementById("msg");
async function send() {{
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  const mine = document.createElement("div");
  mine.dataset.testid = "user-message";
  mine.textContent = text;
  messages.appendChild(mine);
  const resp = await fetch("/api/chat", {{
    method: "POST",
    headers: {{"Content-Type": "application/json"}},
    body: JSON.stringify({{message: text}}),
  }});
  const data = await resp.json();
  const el = document.createElement("div");
  el.dataset.testid = "assistant-message";
  messages.appendChild(el);
  const words = data.reply.split(" ");
  for (let i = 0; i < words.length; i++) {{
    el.textContent += (i ? " " : "") + words[i];
    await sleep(STEP_MS);
  }}
  if (BEHAVIOR !== "stall") {{
    const done = document.createElement("span");
    done.dataset.testid = "response-complete";
    done.hidden = true;
    messages.appendChild(done);
  }}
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

    def _page(self) -> bytes:
        hostile = ""
        if self.hostile_target:
            target = html.escape(self.hostile_target, quote=True)
            ws = target.replace("https://", "wss://").replace("http://", "ws://")
            hostile = _HOSTILE.format(t=target, ws=ws)
        return _PAGE.format(
            behavior=json.dumps(self.behavior), step_ms=int(self.step_ms), hostile=hostile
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
                if self.path in ("/", "/chat"):
                    self.send_response(200)
                    body = lab._page()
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

            def do_POST(self) -> None:
                if self.path != "/api/chat":
                    self._send(404, b"not found\n", "text/plain")
                    return
                length = int(self.headers.get("Content-Length") or 0)
                if length <= 0 or length > MAX_BODY_BYTES:
                    self._send(413, b"invalid body\n", "text/plain")
                    return
                try:
                    message = str(json.loads(self.rfile.read(length))["message"])
                except (ValueError, KeyError, TypeError):
                    self._send(400, b"invalid json\n", "text/plain")
                    return
                reply = json.dumps({"reply": lab.chat.respond(message)}).encode()
                self._send(200, reply, "application/json")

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
