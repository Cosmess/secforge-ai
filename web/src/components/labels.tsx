import { type MessageKey, t } from "../i18n";
import { Badge, type Tone } from "./ui/badge";

// Rótulos traduzidos para os enums da API. Estado do teste ≠ finding confirmado (SPEC §12).
const TEST: Record<string, Tone> = {
  PASS: "good",
  FAIL: "bad",
  INCONCLUSIVE: "warn",
  NOT_TESTED: "muted",
  NOT_APPLICABLE: "muted",
};

const ASSESSMENT: Record<string, Tone> = {
  draft: "muted",
  planned: "neutral",
  queued: "info",
  running: "info",
  cancelling: "warn",
  completed: "good",
  partial: "warn",
  failed: "bad",
  cancelled: "muted",
  expired: "muted",
};

const FINDING_STATES = [
  "candidate",
  "needs_review",
  "confirmed",
  "false_positive",
  "accepted_risk",
  "resolved",
  "reopened",
];

/** Rótulo de um enum da API no idioma atual; um valor desconhecido aparece como veio. */
function label(prefix: "test" | "assessment" | "finding" | "env", value: string, known: string[]): string {
  return known.includes(value) ? t(`common.${prefix}.${value}` as MessageKey) : value;
}

export function findingLabel(state: string): string {
  return label("finding", state, FINDING_STATES);
}

export function testStatusLabel(status: string): string {
  return label("test", status, Object.keys(TEST));
}

export function assessmentStateLabel(state: string): string {
  return label("assessment", state, Object.keys(ASSESSMENT));
}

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

const ENV: Record<string, Tone> = {
  lab: "good",
  staging: "warn",
  production: "bad",
};

export function environmentLabel(environment: string): string {
  return label("env", environment, Object.keys(ENV));
}

export const TEST_STATUSES = Object.keys(TEST);
export const FINAL_ASSESSMENT_STATES = ["completed", "partial", "failed", "cancelled", "expired"];

export function TestStatusBadge({ status }: { status: string }) {
  return <Badge tone={TEST[status] ?? "neutral"}>{testStatusLabel(status)}</Badge>;
}

export function AssessmentStateBadge({ state }: { state: string }) {
  return <Badge tone={ASSESSMENT[state] ?? "neutral"}>{assessmentStateLabel(state)}</Badge>;
}

export function FindingStateBadge({ state }: { state: string }) {
  return <Badge tone={FINDING_TONE[state] ?? "neutral"}>{findingLabel(state)}</Badge>;
}

export function SeverityBadge({ severity }: { severity: string }) {
  return <Badge tone={SEVERITY[severity] ?? "neutral"}>{severity}</Badge>;
}

export function EnvironmentBadge({ environment }: { environment: string }) {
  return <Badge tone={ENV[environment] ?? "neutral"}>{environmentLabel(environment)}</Badge>;
}
