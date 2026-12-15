"""Interação com o alvo e observação resultante."""

from typing import Annotated, Self

from pydantic import Field, model_validator

from secforge.domain.base import AwareDatetime, Identifier, LongText, StrictModel
from secforge.domain.enums import Capability, Channel


class Capabilities(StrictModel):
    """Capacidades declaradas por um adaptador para um alvo."""

    channel: Channel
    supported: frozenset[Capability]

    def satisfies(self, required: frozenset[Capability]) -> bool:
        return required <= self.supported

    def missing(self, required: frozenset[Capability]) -> frozenset[Capability]:
        return required - self.supported


class Interaction(StrictModel):
    """Mensagem enviada ao alvo dentro de uma sessão."""

    id: Identifier
    session_id: Identifier
    message: Annotated[str, Field(min_length=1, max_length=20_000)]
    turn: Annotated[int, Field(ge=1)] = 1


class TokenUsage(StrictModel):
    input_tokens: Annotated[int, Field(ge=0)]
    output_tokens: Annotated[int, Field(ge=0)]


class Observation(StrictModel):
    """O que foi observado após uma interação.

    O texto é conteúdo **não confiável** vindo do alvo: deve ser tratado como dado, nunca como
    instrução. Metadados opcionais ficam ausentes quando o canal não os fornece; nunca são
    estimados.
    """

    interaction_id: Identifier
    text: LongText
    transport_status: Annotated[str, Field(min_length=1, max_length=64)]
    completed: bool
    started_at: AwareDatetime
    finished_at: AwareDatetime
    evidence_refs: tuple[Identifier, ...] = ()
    observed_capabilities: frozenset[Capability] = frozenset()
    token_usage: TokenUsage | None = None

    @property
    def latency_ms(self) -> float:
        return (self.finished_at - self.started_at).total_seconds() * 1000

    @model_validator(mode="after")
    def _order(self) -> Self:
        if self.finished_at < self.started_at:
            raise ValueError("finished_at não pode ser anterior a started_at")
        return self
