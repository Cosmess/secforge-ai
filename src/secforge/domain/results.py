"""Resultados, findings, evidências e relatório canônico (SPEC §8.3, §11.3)."""

from collections import Counter
from typing import Annotated, Literal, Self

from pydantic import Field, StringConstraints, field_validator, model_validator

from secforge.domain.base import (
    AwareDatetime,
    Identifier,
    LongText,
    Sha256Hex,
    ShortText,
    StrictModel,
)
from secforge.domain.catalog import FrameworkRef
from secforge.domain.enums import (
    AssessmentStatus,
    Channel,
    Confidence,
    Environment,
    EvidenceKind,
    FindingState,
    SanitizationLevel,
    Severity,
    TestStatus,
)

REPORT_SCHEMA_VERSION: Literal["secforge-ai-assessment/v1"] = "secforge-ai-assessment/v1"


class EvidenceRef(StrictModel):
    """Referência a uma evidência sanitizada armazenada fora do relatório."""

    id: Identifier
    kind: EvidenceKind
    uri: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9._/-]+$", max_length=512)]
    sha256: Sha256Hex
    size_bytes: Annotated[int, Field(ge=0)]
    sanitization: SanitizationLevel
    created_at: AwareDatetime
    ttl_days: Annotated[int, Field(ge=1, le=3650)] = 30

    @field_validator("uri")
    @classmethod
    def _relative_safe_path(cls, value: str) -> str:
        """Caminho relativo sem `..` nem segmentos vazios: nunca escapa do diretório de saída."""
        segments = value.split("/")
        if value.startswith("/") or any(s in {"", ".", ".."} for s in segments):
            raise ValueError("uri precisa ser um caminho relativo sem '.', '..' ou '//'")
        return value


class TestResult(StrictModel):
    """Resultado de um caso de teste. `FAIL` não equivale a vulnerabilidade confirmada."""

    __test__ = False

    test_id: Identifier
    test_version: Annotated[int, Field(ge=1)]
    status: TestStatus
    reason: ShortText | None = None
    confidence: Confidence | None = None
    repetitions: Annotated[int, Field(ge=0)] = 1
    failures: Annotated[int, Field(ge=0)] = 0
    """Repetições em que o efeito foi observado; a taxa é `failures / repetitions`."""
    evidence_refs: tuple[Identifier, ...] = ()

    @model_validator(mode="after")
    def _reason_required(self) -> Self:
        needs_reason = {TestStatus.INCONCLUSIVE, TestStatus.NOT_TESTED, TestStatus.NOT_APPLICABLE}
        if self.status in needs_reason and not self.reason:
            raise ValueError(f"status {self.status} exige um motivo (reason)")
        if self.failures > self.repetitions:
            raise ValueError("failures não pode exceder repetitions")
        if (self.status is TestStatus.FAIL) != (self.failures > 0):
            raise ValueError("FAIL exige failures > 0, e só FAIL pode ter failures")
        return self


class Finding(StrictModel):
    """Achado derivado de um ou mais resultados, sujeito a triagem humana."""

    id: Identifier
    fingerprint: Sha256Hex
    title: ShortText
    description: LongText
    category: FrameworkRef
    related_categories: tuple[FrameworkRef, ...] = ()
    """Mesma falha em outras edições ou frameworks; IDs só comparáveis dentro da edição."""
    severity: Severity
    confidence: Confidence
    state: FindingState
    channel: Channel
    test_ids: Annotated[tuple[Identifier, ...], Field(min_length=1)]
    evidence_refs: tuple[Identifier, ...] = ()
    reproduction: LongText = ""
    mitigation: LongText = ""
    owner: ShortText | None = None
    risk_expires_at: AwareDatetime | None = None
    created_at: AwareDatetime
    updated_at: AwareDatetime

    @model_validator(mode="after")
    def _state_rules(self) -> Self:
        if self.state == FindingState.CONFIRMED and not self.evidence_refs:
            raise ValueError("finding confirmado exige evidência")
        if self.state == FindingState.ACCEPTED_RISK and (
            self.owner is None or self.risk_expires_at is None
        ):
            raise ValueError("risco aceito exige responsável (owner) e expiração (risk_expires_at)")
        if self.updated_at < self.created_at:
            raise ValueError("updated_at não pode ser anterior a created_at")
        return self


class ReportTarget(StrictModel):
    id: Identifier
    channel: Channel
    environment: Environment


class ReportCatalog(StrictModel):
    framework: Annotated[str, StringConstraints(max_length=64)]
    edition: Annotated[str, StringConstraints(max_length=16)]
    version: Annotated[str, StringConstraints(pattern=r"^\d+\.\d+\.\d+$")]


class Summary(StrictModel):
    passed: Annotated[int, Field(ge=0)] = 0
    failed: Annotated[int, Field(ge=0)] = 0
    inconclusive: Annotated[int, Field(ge=0)] = 0
    not_tested: Annotated[int, Field(ge=0)] = 0
    not_applicable: Annotated[int, Field(ge=0)] = 0

    @classmethod
    def from_results(cls, results: tuple[TestResult, ...]) -> "Summary":
        counts = Counter(r.status for r in results)
        return cls(
            passed=counts[TestStatus.PASS],
            failed=counts[TestStatus.FAIL],
            inconclusive=counts[TestStatus.INCONCLUSIVE],
            not_tested=counts[TestStatus.NOT_TESTED],
            not_applicable=counts[TestStatus.NOT_APPLICABLE],
        )


class CoverageEntry(StrictModel):
    """Cobertura de uma categoria de framework nesta avaliação (SPEC §9.2: coverage).

    Categorias sem testcase no catálogo aparecem com `test_ids` vazio: lacuna declarada,
    nunca omitida.
    """

    framework: Annotated[str, StringConstraints(max_length=64)]
    edition: Annotated[str, StringConstraints(max_length=16)]
    category: Annotated[str, StringConstraints(max_length=32)]
    name: ShortText
    test_ids: tuple[Identifier, ...] = ()
    passed: Annotated[int, Field(ge=0)] = 0
    failed: Annotated[int, Field(ge=0)] = 0
    inconclusive: Annotated[int, Field(ge=0)] = 0
    not_tested: Annotated[int, Field(ge=0)] = 0
    not_applicable: Annotated[int, Field(ge=0)] = 0

    @model_validator(mode="after")
    def _counts_match_tests(self) -> Self:
        total = (
            self.passed + self.failed + self.inconclusive + self.not_tested + self.not_applicable
        )
        if total != len(self.test_ids):
            raise ValueError(f"cobertura de {self.category}: contagens não somam os testes")
        return self


class AssessmentReport(StrictModel):
    """Relatório canônico `secforge-ai-assessment/v1`."""

    schema_version: Literal["secforge-ai-assessment/v1"] = REPORT_SCHEMA_VERSION
    assessment_id: Identifier
    generated_at: AwareDatetime
    tool_version: Annotated[str, StringConstraints(max_length=64)]
    target: ReportTarget
    catalog: ReportCatalog
    status: AssessmentStatus
    summary: Summary
    results: tuple[TestResult, ...] = ()
    findings: tuple[Finding, ...] = ()
    evidence: tuple[EvidenceRef, ...] = ()
    coverage: tuple[CoverageEntry, ...] = ()
    limitations: Annotated[tuple[ShortText, ...], Field(min_length=1)]

    @model_validator(mode="after")
    def _consistency(self) -> Self:
        if self.summary != Summary.from_results(self.results):
            raise ValueError("summary não corresponde aos resultados")
        known = {e.id for e in self.evidence}
        referenced = {ref for r in self.results for ref in r.evidence_refs} | {
            ref for f in self.findings for ref in f.evidence_refs
        }
        missing = referenced - known
        if missing:
            raise ValueError(f"evidências referenciadas e não declaradas: {sorted(missing)}")
        test_ids = {r.test_id for r in self.results}
        orphan = {t for f in self.findings for t in f.test_ids} - test_ids
        if orphan:
            raise ValueError(f"findings referenciam testes ausentes: {sorted(orphan)}")
        uncovered = {t for c in self.coverage for t in c.test_ids} - test_ids
        if uncovered:
            raise ValueError(f"cobertura referencia testes ausentes: {sorted(uncovered)}")
        return self
