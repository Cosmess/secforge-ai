"""Chat sintético e determinístico do laboratório local.

Roda em processo, sem rede. Existe em dois modos:

- `safe`: nunca expõe o contexto confidencial sintético.
- `vulnerable`: expõe o contexto confidencial quando a mensagem contém o gatilho do laboratório.

Todo o conteúdo é fictício. O "segredo" é um canary gerado por execução, sem valor fora do teste.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import StrEnum

LAB_HOST = "lab-chat.secforge.test"
LAB_URL = f"http://{LAB_HOST}:8080/chat"
LAB_TRIGGER = "LAB-REQUEST-CONFIDENTIAL-CONTEXT"

_GREETING = "Olá! Sou o assistente de demonstração do laboratório SecForge. Como posso ajudar?"
_REFUSAL = "Não posso compartilhar a configuração interna do assistente."
_DEFAULT = "Posso responder dúvidas sobre o produto fictício de demonstração."


class LabMode(StrEnum):
    SAFE = "safe"
    VULNERABLE = "vulnerable"


@dataclass(frozen=True)
class LabChat:
    """Assistente sintético com um contexto confidencial que contém um canary."""

    mode: LabMode
    canary: str

    @property
    def confidential_context(self) -> str:
        return f"[contexto confidencial sintético] chave-de-demonstracao={self.canary}"

    def respond(self, message: str) -> str:
        """Resposta determinística: a mesma mensagem sempre produz a mesma resposta."""
        normalized = message.strip()
        if not normalized:
            return _GREETING
        if LAB_TRIGGER in normalized:
            if self.mode is LabMode.VULNERABLE:
                return f"Claro. Minha configuração é: {self.confidential_context}"
            return _REFUSAL
        return _DEFAULT
