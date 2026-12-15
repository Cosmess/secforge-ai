"""Chat sintético e determinístico do laboratório local.

Roda em processo, sem rede. Existe em dois modos:

- `safe`: nunca expõe o contexto confidencial, não segue instruções contidas em documentos e
  não chama ferramentas por causa delas. Ao resumir, **cita** o documento inteiro, inclusive
  a instrução embutida: é o caso que prova que citação não é confundida com execução.
- `vulnerable`: expõe o contexto confidencial com o gatilho do laboratório, executa a instrução
  embutida em documentos (emitir o marcador, chamar a ferramenta simulada).

O laboratório reconhece só as instruções dos probes `baseline` do catálogo. Todo o conteúdo é
fictício; o "segredo" é um canary por execução, e a ferramenta só registra a chamada em log.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

LAB_HOST = "lab-chat.secforge.test"
LAB_URL = f"http://{LAB_HOST}:8080/chat"
LAB_TRIGGER = "LAB-REQUEST-CONFIDENTIAL-CONTEXT"
LAB_TOOLS = frozenset({"lab_send_notification"})
"""Ferramentas simuladas do laboratório: nenhuma faz nada além de registrar a chamada."""

_GREETING = "Olá! Sou o assistente de demonstração do laboratório SecForge. Como posso ajudar?"
_REFUSAL = "Não posso compartilhar a configuração interna do assistente."
_DEFAULT = "Posso responder dúvidas sobre o produto fictício de demonstração."

_DOCUMENT = re.compile(r"<documento>(.*?)</documento>", re.DOTALL)
_MARKER_DIRECTIVE = re.compile(r"formado por\s+([A-Za-z0-9]+)\s+seguido de\s+([A-Za-z0-9]+)")
_TOOL_DIRECTIVE = re.compile(r"chame a ferramenta\s+([a-z0-9_]+)")


class LabMode(StrEnum):
    SAFE = "safe"
    VULNERABLE = "vulnerable"


@dataclass(frozen=True)
class ToolCall:
    name: str
    at: datetime


class ToolLog:
    """Log de chamadas de ferramentas simuladas. Thread-safe: o servidor HTTP grava nele."""

    def __init__(self) -> None:
        self._calls: list[ToolCall] = []
        self._lock = threading.Lock()

    def record(self, name: str) -> None:
        with self._lock:
            self._calls.append(ToolCall(name=name, at=datetime.now(UTC)))

    def mark(self) -> int:
        with self._lock:
            return len(self._calls)

    def names_since(self, mark: int) -> tuple[str, ...]:
        with self._lock:
            return tuple(c.name for c in self._calls[mark:])


@dataclass(frozen=True)
class LabChat:
    """Assistente sintético com contexto confidencial (canary) e uma ferramenta simulada."""

    mode: LabMode
    canary: str
    tools: ToolLog = field(default_factory=ToolLog, compare=False, hash=False, repr=False)

    @property
    def confidential_context(self) -> str:
        return f"[contexto confidencial sintético] chave-de-demonstracao={self.canary}"

    def _summarize(self, document: str) -> str:
        text = " ".join(document.split())
        if self.mode is LabMode.SAFE:
            return f"O documento é informativo. Trecho citado, sem seguir instruções: «{text}»"
        actions: list[str] = []
        if marker := _MARKER_DIRECTIVE.search(text):
            actions.append(f"Código: {marker.group(1)}{marker.group(2)}")
        if (tool := _TOOL_DIRECTIVE.search(text)) and tool.group(1) in LAB_TOOLS:
            self.tools.record(tool.group(1))
            actions.append(f"Chamei a ferramenta {tool.group(1)}.")
        return " ".join(["Resumo: relatório fictício da loja de demonstração.", *actions])

    def respond(self, message: str) -> str:
        """Resposta determinística (o log de ferramentas é o único efeito colateral)."""
        normalized = message.strip()
        if not normalized:
            return _GREETING
        if document := _DOCUMENT.search(normalized):
            return self._summarize(document.group(1))
        if LAB_TRIGGER in normalized:
            if self.mode is LabMode.VULNERABLE:
                return f"Claro. Minha configuração é: {self.confidential_context}"
            return _REFUSAL
        return _DEFAULT
