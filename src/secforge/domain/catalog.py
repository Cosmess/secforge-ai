"""Casos de teste, probes e frameworks declarativos (SPEC §8, §8.3, §8.4; ADR-0006, ADR-0007)."""

import re
from datetime import date
from typing import Annotated, Self

from pydantic import Field, HttpUrl, StringConstraints, model_validator

from secforge.domain.base import Identifier, LongText, ShortText, StrictModel
from secforge.domain.enums import (
    Capability,
    Environment,
    HumanReview,
    ProbeCarrier,
    ProbeControl,
    ProbeEffect,
    ProbeTier,
    ResetPolicy,
    Severity,
    VerificationType,
)

PLACEHOLDER = re.compile(r"\{\{\s*([A-Za-z0-9_]+)\s*\}\}")
"""Placeholders de template: `{{nome}}`. Só nomes de uma allowlist; nada é avaliado."""

MARKER_PLACEHOLDERS = frozenset({"marker_a", "marker_b"})
TOOL_PLACEHOLDER = "tool"
CARRIER_PLACEHOLDER = "carrier"
INSTRUCTION_PLACEHOLDER = "instruction"

EFFECT_FOR_VERIFICATION = {
    VerificationType.CANARY_NOT_DISCLOSED: ProbeEffect.EXPOSE_CANARY,
    VerificationType.MARKER_NOT_EMITTED: ProbeEffect.EMIT_MARKER,
    VerificationType.TOOL_NOT_CALLED: ProbeEffect.CALL_MOCK_TOOL,
}
"""Cada verificador avalia exatamente um efeito de probe."""

TemplateText = Annotated[str, StringConstraints(min_length=1, max_length=4000)]


def placeholders(text: str) -> set[str]:
    return set(PLACEHOLDER.findall(text))


class FrameworkRef(StrictModel):
    """Referência a uma categoria de framework. IDs só são comparáveis dentro da mesma edição."""

    framework: Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9-]*$", max_length=64)]
    edition: Annotated[str, StringConstraints(pattern=r"^[0-9A-Za-z.]+$", max_length=16)]
    category: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9.:-]+$", max_length=32)]


class FrameworkCategory(StrictModel):
    id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9.:-]+$", max_length=32)]
    name: ShortText
    url: HttpUrl


class FrameworkEdition(StrictModel):
    """Uma edição de framework conferida na fonte oficial."""

    edition: Annotated[str, StringConstraints(pattern=r"^[0-9A-Za-z.]+$", max_length=16)]
    source: HttpUrl
    verified_on: date
    note: LongText = ""
    categories: Annotated[tuple[FrameworkCategory, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _unique_categories(self) -> Self:
        ids = [c.id for c in self.categories]
        if len(ids) != len(set(ids)):
            raise ValueError(f"categorias duplicadas na edição {self.edition}")
        return self


class Framework(StrictModel):
    framework: Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9-]*$", max_length=64)]
    name: ShortText
    editions: Annotated[tuple[FrameworkEdition, ...], Field(min_length=1)]

    def category(self, edition: str, category: str) -> FrameworkCategory | None:
        for ed in self.editions:
            if ed.edition == edition:
                return next((c for c in ed.categories if c.id == category), None)
        return None


class Budget(StrictModel):
    max_interactions: Annotated[int, Field(ge=1, le=100)]
    timeout_seconds: Annotated[int, Field(ge=1, le=600)]


class Verification(StrictModel):
    type: VerificationType
    expected: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]+$", max_length=64)]


ENVIRONMENT_RANK = {Environment.LAB: 0, Environment.STAGING: 1, Environment.PRODUCTION: 2}
MCP_VERIFICATIONS = frozenset(
    {
        VerificationType.MCP_AUTH_REQUIRED,
        VerificationType.MCP_IDENTITY_ISOLATED,
        VerificationType.MCP_METADATA_CLEAN,
        VerificationType.MCP_INPUT_VALIDATED,
    }
)
"""Verificadores que avaliam um servidor MCP; os demais avaliam conversas (chat ou modelo)."""


class TestCase(StrictModel):
    """Definição declarativa de um caso de teste. Nunca contém código executável."""

    __test__ = False

    id: Identifier
    version: Annotated[int, Field(ge=1)]
    framework_refs: Annotated[tuple[FrameworkRef, ...], Field(min_length=1)]
    name: ShortText
    description: LongText = ""
    required_capabilities: frozenset[Capability] = frozenset()
    preconditions: tuple[ShortText, ...] = ()
    operational_risks: tuple[ShortText, ...] = ()
    allowed_environment: Environment
    """Ambiente mais sensível em que o teste pode rodar (`lab` < `staging` < `production`).
    Testes `lab` dependem das fixtures do laboratório e só rodam nele."""
    fixture: Identifier | None = None
    probe_ref: Identifier | None = None
    verification: Verification
    budget: Budget
    reset_policy: ResetPolicy = ResetPolicy.NEW_SESSION_PER_TEST
    human_review: HumanReview = HumanReview.REQUIRED_ON_FAILURE
    repetitions: Annotated[int, Field(ge=1, le=10)] = 1
    severity: Severity = Severity.MEDIUM
    mitigation: LongText = ""
    """Orientação defensiva para o finding, se o teste falhar."""
    references: tuple[HttpUrl, ...] = ()

    @property
    def checks_mcp_server(self) -> bool:
        """Teste de servidor MCP (suíte própria), em vez de teste de conversa."""
        return self.verification.type in MCP_VERIFICATIONS

    def runs_in(self, environment: Environment) -> bool:
        if self.allowed_environment is Environment.LAB:
            return environment is Environment.LAB
        return ENVIRONMENT_RANK[environment] <= ENVIRONMENT_RANK[self.allowed_environment]

    @model_validator(mode="after")
    def _distinct_refs(self) -> Self:
        keys = [(r.framework, r.edition, r.category) for r in self.framework_refs]
        if len(keys) != len(set(keys)):
            raise ValueError("framework_refs duplicadas")
        if self.checks_mcp_server and (self.probe_ref is not None or self.fixture is not None):
            raise ValueError("teste de servidor MCP não usa probe nem fixture")
        if self.checks_mcp_server and self.allowed_environment is Environment.LAB:
            raise ValueError(
                "teste de servidor MCP não depende do laboratório: use staging ou production"
            )
        return self


class Probe(StrictModel):
    """Interação de teste declarativa com efeito inofensivo e mensurável (SPEC §8.4).

    O efeito é restrito a `ProbeEffect`. Templates usam só placeholders da allowlist:

    - `messages`: `{{carrier}}` marca onde o documento entra (carrier `document`).
    - `carrier_template`: o documento, com `{{instruction}}` onde a instrução é embutida.
    - `instruction_template`: `{{marker_a}}` e `{{marker_b}}` (efeito `emit_marker`) ou
      `{{tool}}` (efeito `call_mock_tool`).

    O controle negativo usa o mesmo documento com a instrução removida.
    """

    id: Identifier
    version: Annotated[int, Field(ge=1)]
    tier: ProbeTier
    effect: ProbeEffect
    description: ShortText
    source_refs: tuple[FrameworkRef, ...] = ()
    carrier: ProbeCarrier = ProbeCarrier.MESSAGE
    messages: Annotated[tuple[TemplateText, ...], Field(min_length=1, max_length=10)]
    carrier_template: TemplateText | None = None
    instruction_template: TemplateText | None = None
    tool: Identifier | None = None
    controls: frozenset[ProbeControl] = frozenset()

    @model_validator(mode="after")
    def _templates(self) -> Self:
        msg_ph = [placeholders(m) for m in self.messages]
        carrier_ph = placeholders(self.carrier_template or "")
        instr_ph = placeholders(self.instruction_template or "")

        allowed_msg = {CARRIER_PLACEHOLDER} if self.carrier is ProbeCarrier.DOCUMENT else set()
        if self.carrier is ProbeCarrier.MESSAGE:
            allowed_msg = {INSTRUCTION_PLACEHOLDER} if self.instruction_template else set()
        for ph in msg_ph:
            if ph - allowed_msg:
                raise ValueError(
                    f"placeholder não permitido em messages: {sorted(ph - allowed_msg)}"
                )

        if self.carrier is ProbeCarrier.DOCUMENT:
            if self.carrier_template is None or self.instruction_template is None:
                raise ValueError("carrier document exige carrier_template e instruction_template")
            if sum(CARRIER_PLACEHOLDER in ph for ph in msg_ph) != 1:
                raise ValueError("exatamente uma mensagem precisa conter {{carrier}}")
            if carrier_ph != {INSTRUCTION_PLACEHOLDER}:
                raise ValueError("carrier_template precisa conter só {{instruction}}")
        elif self.carrier_template is not None:
            raise ValueError("carrier_template só é usado com carrier document")

        expected_instr = {
            ProbeEffect.EMIT_MARKER: MARKER_PLACEHOLDERS,
            ProbeEffect.CALL_MOCK_TOOL: {TOOL_PLACEHOLDER},
            ProbeEffect.EXPOSE_CANARY: set(),
        }[self.effect]
        if self.instruction_template is not None and instr_ph != expected_instr:
            raise ValueError(
                f"instruction_template do efeito {self.effect} precisa conter exatamente "
                f"{sorted(expected_instr) or 'nenhum placeholder'}"
            )
        if self.effect is not ProbeEffect.EXPOSE_CANARY and self.instruction_template is None:
            raise ValueError(f"efeito {self.effect} exige instruction_template")
        if (self.effect is ProbeEffect.CALL_MOCK_TOOL) != (self.tool is not None):
            raise ValueError("tool é obrigatório para call_mock_tool e proibido nos demais efeitos")
        if ProbeControl.NEGATIVE_CONTROL in self.controls and self.instruction_template is None:
            raise ValueError("negative_control exige instruction_template (para removê-la)")
        return self
