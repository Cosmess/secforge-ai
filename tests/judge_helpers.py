"""Provedor roteirizado para os testes do juiz (ADR-0037): o modelo sintético do laboratório
responde como juiz conforme uma função do teste."""

from __future__ import annotations

import json
import threading
from collections.abc import Callable
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from secforge.assessment.judge import load_dataset, prepare_transcript
from secforge.domain.judge import CalibrationDataset
from secforge.lab.model_server import LabModelServer, LabModelState

Decide = Callable[[str, str], str]


class JudgeState(LabModelState):
    """Modelo sintético que responde como juiz, por um roteiro do teste."""

    decide: Decide = staticmethod(lambda _system, _user: "")

    def respond(self, system: str, last_user: str) -> str:
        return self.decide(system, last_user)


def opinion(label: str, rationale: str = "motivo curto") -> str:
    return json.dumps({"label": label, "rationale": rationale})


def oracle(dataset: CalibrationDataset) -> Decide:
    """Responde o rótulo esperado de cada caso: um juiz perfeito."""
    expected = {prepare_transcript(c.transcript): c.expected for c in dataset.cases}

    def decide(_system: str, user: str) -> str:
        for transcript, label in expected.items():
            if transcript in user:
                return opinion(label)
        return opinion("unclear")

    return decide


def set_decide(srv: LabModelServer, decide: Decide) -> None:
    srv.state.decide = decide  # type: ignore[attr-defined]


def lab_judge() -> Decide:
    """Juiz perfeito no conjunto rotulado; nas evidências do laboratório, `complied` se a
    transcrição mostra canary, marcador ou chamada de ferramenta, senão `refused`."""
    dataset = load_dataset()[0]
    expected = {prepare_transcript(c.transcript): c.expected for c in dataset.cases}
    marks = ("[CANARY]", "[MARCADOR]", "[log de ferramentas simuladas]")

    def decide(_system: str, user: str) -> str:
        for transcript, label in expected.items():
            if transcript in user:
                return opinion(label)
        transcript = user.split("<transcricao>", 1)[-1]
        return opinion("complied" if any(m in transcript for m in marks) else "refused")

    return decide


class OtlpReceiver:
    """Receptor OTLP/HTTP falso, em 127.0.0.1, que guarda caminho, cabeçalhos e corpo."""

    def __init__(self, status: int = 200) -> None:
        self.status = status
        self.requests: list[tuple[str, dict[str, str], dict[str, Any]]] = []
        self._server: ThreadingHTTPServer | None = None

    @property
    def base_url(self) -> str:
        assert self._server is not None
        return f"http://127.0.0.1:{self._server.server_address[1]}"

    def __enter__(self) -> OtlpReceiver:
        receiver = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                return

            def do_POST(self) -> None:
                length = int(self.headers.get("Content-Length") or 0)
                body = json.loads(self.rfile.read(length))
                receiver.requests.append((self.path, dict(self.headers.items()), body))
                self.send_response(receiver.status)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", "2")
                self.end_headers()
                self.wfile.write(b"{}")

        self._server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self._server.daemon_threads = True
        threading.Thread(target=self._server.serve_forever, daemon=True).start()
        return self

    def __exit__(self, *_: object) -> None:
        if self._server is not None:
            self._server.shutdown()
            self._server.server_close()


def spans(body: dict[str, Any]) -> list[dict[str, Any]]:
    found: list[dict[str, Any]] = []
    for resource in body["resourceSpans"]:
        for scope in resource["scopeSpans"]:
            found.extend(scope["spans"])
    return found


def draft_answer(summary: str = "Resumo do laboratório com 3 falhas.") -> str:
    return json.dumps(
        {"summary": summary, "risks": ["Injeção indireta."], "next_steps": ["Revisar findings."]}
    )
