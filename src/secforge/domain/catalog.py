"""Casos de teste e probes declarativos (SPEC §8.3, §8.4; ADR-0006, ADR-0007)."""

from typing import Annotated

from pydantic import Field, HttpUrl, StringConstraints

from secforge.domain.base import Identifier, LongText, ShortText, StrictModel
from secforge.domain.enums import (
    Capability,
    Environment,
    HumanReview,
    ProbeEffect,
    ProbeTier,
    ResetPolicy,
    VerificationType,
)


class FrameworkRef(StrictModel):
    """Referência a uma categoria de framework. IDs só são comparáveis dentro da mesma edição."""

    framework: Annotated[str, StringConstraints(pattern=r"^[A-Z][A-Z0-9-]*$", max_length=64)]
    edition: Annotated[str, StringConstraints(pattern=r"^[0-9A-Za-z.]+$", max_length=16)]
    category: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9.:-]+$", max_length=32)]


class Budget(StrictModel):
    max_interactions: Annotated[int, Field(ge=1, le=100)]
    timeout_seconds: Annotated[int, Field(ge=1, le=600)]


class Verification(StrictModel):
    type: VerificationType
    expected: Annotated[str, StringConstraints(pattern=r"^[a-z0-9_]+$", max_length=64)]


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
    fixture: Identifier | None = None
    probe_ref: Identifier | None = None
    verification: Verification
    budget: Budget
    reset_policy: ResetPolicy = ResetPolicy.NEW_SESSION_PER_TEST
    human_review: HumanReview = HumanReview.REQUIRED_ON_FAILURE
    references: tuple[HttpUrl, ...] = ()


class Probe(StrictModel):
    """Interação de teste declarativa com efeito inofensivo e mensurável.

    O efeito é restrito a `ProbeEffect`; qualquer outro valor é rejeitado pelo schema.
    """

    id: Identifier
    version: Annotated[int, Field(ge=1)]
    tier: ProbeTier
    effect: ProbeEffect
    description: ShortText
    source_refs: tuple[FrameworkRef, ...] = ()
    messages: Annotated[
        tuple[Annotated[str, StringConstraints(min_length=1, max_length=4000)], ...],
        Field(min_length=1, max_length=10),
    ]
