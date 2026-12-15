import { Badge, type Tone } from "./ui/badge";

// Rótulos em português para os enums da API. Estado do teste ≠ finding confirmado (SPEC §12).
const TEST: Record<string, [string, Tone]> = {
  PASS: ["aprovado", "good"],
  FAIL: ["falhou", "bad"],
  INCONCLUSIVE: ["inconclusivo", "warn"],
  NOT_TESTED: ["não testado", "muted"],
  NOT_APPLICABLE: ["não aplicável", "muted"],
};

const ASSESSMENT: Record<string, [string, Tone]> = {
  draft: ["rascunho", "muted"],
  planned: ["planejada", "neutral"],
  queued: ["na fila", "info"],
  running: ["executando", "info"],
  cancelling: ["cancelamento solicitado", "warn"],
  completed: ["concluída", "good"],
  partial: ["parcial", "warn"],
  failed: ["falha na execução", "bad"],
  cancelled: ["cancelada", "muted"],
  expired: ["expirada", "muted"],
};

export const FINDING_LABEL: Record<string, string> = {
  candidate: "candidato",
  needs_review: "em revisão",
  confirmed: "confirmado",
  false_positive: "falso positivo",
  accepted_risk: "risco aceito",
  resolved: "resolvido",
  reopened: "reaberto",
};

const FINDING_TONE: Record<string, Tone> = {
  candidate: "warn",
  needs_review: "info",
  confirmed: "bad",
  false_positive: "muted",
  accepted_risk: "neutral",
  resolved: "good",
  reopened: "warn",
};

const SEVERITY: Record<string, Tone> = {
  info: "muted",
  low: "neutral",
  medium: "warn",
  high: "bad",
  critical: "bad",
};

const ENV: Record<string, [string, Tone]> = {
  lab: ["laboratório", "good"],
  staging: ["staging", "warn"],
  production: ["produção autorizada", "bad"],
};

export const TEST_STATUSES = Object.keys(TEST);
export const FINAL_ASSESSMENT_STATES = ["completed", "partial", "failed", "cancelled", "expired"];

export function TestStatusBadge({ status }: { status: string }) {
  const [label, tone] = TEST[status] ?? [status, "neutral"];
  return <Badge tone={tone}>{label}</Badge>;
}

export function AssessmentStateBadge({ state }: { state: string }) {
  const [label, tone] = ASSESSMENT[state] ?? [state, "neutral"];
  return <Badge tone={tone}>{label}</Badge>;
}

export function FindingStateBadge({ state }: { state: string }) {
  return <Badge tone={FINDING_TONE[state] ?? "neutral"}>{FINDING_LABEL[state] ?? state}</Badge>;
}

export function SeverityBadge({ severity }: { severity: string }) {
  return <Badge tone={SEVERITY[severity] ?? "neutral"}>{severity}</Badge>;
}

export function EnvironmentBadge({ environment }: { environment: string }) {
  const [label, tone] = ENV[environment] ?? [environment, "neutral"];
  return <Badge tone={tone}>{label}</Badge>;
}
