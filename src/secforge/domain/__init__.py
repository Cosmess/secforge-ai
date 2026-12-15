"""Contratos de domínio do SecForge AI.

Regra de arquitetura: este pacote depende apenas da biblioteca padrão e do Pydantic
(verificado em `tests/architecture`).
"""

from secforge.domain.catalog import Budget, FrameworkRef, Probe, TestCase, Verification
from secforge.domain.enums import (
    AssessmentStatus,
    Capability,
    Channel,
    Confidence,
    Environment,
    EvidenceKind,
    FindingState,
    HumanReview,
    ProbeEffect,
    ProbeTier,
    ResetPolicy,
    SanitizationLevel,
    Severity,
    TestStatus,
    VerificationType,
)
from secforge.domain.interaction import Capabilities, Interaction, Observation, TokenUsage
from secforge.domain.results import (
    REPORT_SCHEMA_VERSION,
    AssessmentReport,
    EvidenceRef,
    Finding,
    ReportCatalog,
    ReportTarget,
    Summary,
    TestResult,
)
from secforge.domain.scope import ScopeApproval, TargetDefinition

__all__ = [
    "REPORT_SCHEMA_VERSION",
    "AssessmentReport",
    "AssessmentStatus",
    "Budget",
    "Capabilities",
    "Capability",
    "Channel",
    "Confidence",
    "Environment",
    "EvidenceKind",
    "EvidenceRef",
    "Finding",
    "FindingState",
    "FrameworkRef",
    "HumanReview",
    "Interaction",
    "Observation",
    "Probe",
    "ProbeEffect",
    "ProbeTier",
    "ReportCatalog",
    "ReportTarget",
    "ResetPolicy",
    "SanitizationLevel",
    "ScopeApproval",
    "Severity",
    "Summary",
    "TargetDefinition",
    "TestCase",
    "TestResult",
    "TestStatus",
    "TokenUsage",
    "Verification",
    "VerificationType",
]
