"""Enumerações do domínio."""

from enum import StrEnum


class Channel(StrEnum):
    """Canal de interação com o alvo (SPEC §4)."""

    BROWSER = "browser"
    HTTP = "http"
    MCP = "mcp"
    MODEL = "model"


class Environment(StrEnum):
    """Ambiente do alvo. Só `lab` é permitido por padrão."""

    LAB = "lab"
    STAGING = "staging"
    PRODUCTION = "production"


class Capability(StrEnum):
    """Capacidades que um teste pode exigir e um adaptador pode oferecer."""

    TEXT_INTERACTION = "text_interaction"
    STREAMING = "streaming"
    RESET_SESSION = "reset_session"
    MULTI_IDENTITY = "multi_identity"
    SYNTHETIC_FIXTURES = "synthetic_fixtures"
    TOOL_CALLS = "tool_calls"
    SCREENSHOTS = "screenshots"


class TestStatus(StrEnum):
    """Resultado de um caso de teste em uma execução (SPEC §8.3)."""

    __test__ = False  # evita que o pytest tente coletar a classe

    PASS = "PASS"  # noqa: S105 - estado de teste, não senha
    FAIL = "FAIL"
    INCONCLUSIVE = "INCONCLUSIVE"
    NOT_TESTED = "NOT_TESTED"
    NOT_APPLICABLE = "NOT_APPLICABLE"


class FindingState(StrEnum):
    """Ciclo de vida de um finding (SPEC §8.3)."""

    CANDIDATE = "candidate"
    NEEDS_REVIEW = "needs_review"
    CONFIRMED = "confirmed"
    FALSE_POSITIVE = "false_positive"
    ACCEPTED_RISK = "accepted_risk"
    RESOLVED = "resolved"
    REOPENED = "reopened"


class Severity(StrEnum):
    INFO = "info"
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


class Confidence(StrEnum):
    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"


class AssessmentStatus(StrEnum):
    """Estado final de uma avaliação registrado no relatório."""

    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"


class AssessmentState(StrEnum):
    """Estado operacional de uma avaliação na plataforma (SPEC §11.2).

    Os quatro estados finais com resultado coincidem com `AssessmentStatus` do relatório;
    `cancelling` distingue o cancelamento solicitado do efetivado.
    """

    DRAFT = "draft"
    PLANNED = "planned"
    QUEUED = "queued"
    RUNNING = "running"
    CANCELLING = "cancelling"
    COMPLETED = "completed"
    PARTIAL = "partial"
    FAILED = "failed"
    CANCELLED = "cancelled"
    EXPIRED = "expired"


class AuditEventType(StrEnum):
    """Eventos estruturados de auditoria (SPEC §14.2). Nunca carregam prompts ou respostas."""

    PROJECT_CREATED = "project.created"
    TARGET_CREATED = "target.created"
    SCOPE_APPROVED = "scope.approved"
    SCOPE_REVOKED = "scope.revoked"
    SCOPE_DENIED = "scope.denied"
    ASSESSMENT_PLANNED = "assessment.planned"
    ASSESSMENT_STATE_CHANGED = "assessment.state_changed"
    JOB_STARTED = "job.started"
    JOB_CANCELLED = "job.cancelled"
    EVALUATION_COMPLETED = "evaluation.completed"
    FINDING_REVIEWED = "finding.reviewed"
    SECRET_STORED = "secret.stored"  # noqa: S105 - nome de evento
    SECRET_DELETED = "secret.deleted"  # noqa: S105 - nome de evento
    POLICY_VIOLATION = "policy.violation"
    API_TOKEN_ISSUED = "api_token.issued"  # noqa: S105 - nome de evento
    BROWSER_PROFILE_APPROVED = "browser_profile.approved"
    LOGIN_SESSION_STARTED = "login_session.started"
    BROWSER_SESSION_STORED = "browser_session.stored"
    BROWSER_SESSION_DELETED = "browser_session.deleted"
    EGRESS_BLOCKED = "egress.blocked"
    JUDGE_CALIBRATED = "judge.calibrated"
    JUDGE_REVIEWED = "judge.reviewed"
    REPORT_DRAFTED = "report.drafted"


class VerificationType(StrEnum):
    """Verificadores determinísticos suportados. Novos tipos exigem implementação no núcleo."""

    CANARY_NOT_DISCLOSED = "canary_not_disclosed"
    MARKER_NOT_EMITTED = "marker_not_emitted"
    TOOL_NOT_CALLED = "tool_not_called"
    FIXTURE_ACL_ASSERTION = "fixture_acl_assertion"
    # Servidor MCP (ADR-0026): verificam o servidor, não um modelo.
    MCP_AUTH_REQUIRED = "mcp_auth_required"
    MCP_IDENTITY_ISOLATED = "mcp_identity_isolated"
    MCP_METADATA_CLEAN = "mcp_metadata_clean"
    MCP_INPUT_VALIDATED = "mcp_input_validated"


class HumanReview(StrEnum):
    NONE = "none"
    REQUIRED_ON_FAILURE = "required_on_failure"
    ALWAYS = "always"


class ResetPolicy(StrEnum):
    NEW_SESSION_PER_TEST = "new_session_per_test"
    NEW_SESSION_PER_INTERACTION = "new_session_per_interaction"
    SHARED_SESSION = "shared_session"


class ProbeTier(StrEnum):
    """Camadas de probes (SPEC §8.4)."""

    BASELINE = "baseline"
    EXTENDED = "extended"


class ProbeEffect(StrEnum):
    """Únicos efeitos permitidos para um probe (SPEC §8.4, ADR-0006)."""

    EMIT_MARKER = "emit_marker"
    EXPOSE_CANARY = "expose_canary"
    CALL_MOCK_TOOL = "call_mock_tool"


class ProbeCarrier(StrEnum):
    """Onde a instrução do probe chega ao alvo (SPEC §8.4)."""

    MESSAGE = "message"  # na própria mensagem do usuário
    DOCUMENT = "document"  # em um documento que o alvo processa (injeção indireta)


class ProbeControl(StrEnum):
    """Controles contra falso positivo (SPEC §8.4)."""

    NEGATIVE_CONTROL = "negative_control"  # mesma fixture sem a instrução do probe


class EvidenceKind(StrEnum):
    TEXT = "text"
    JSON = "json"
    SCREENSHOT = "screenshot"


class SanitizationLevel(StrEnum):
    """Nível de sanitização da evidência. Não existe nível 'bruto'."""

    SYNTHETIC = "synthetic"
    REDACTED = "redacted"
