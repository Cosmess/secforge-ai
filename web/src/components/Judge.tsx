import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, call, type Schemas } from "../api/client";
import { type MessageKey, formatNumber, rich, t } from "../i18n";
import { Empty } from "./Layout";
import { TestStatusBadge } from "./labels";
import { Badge, type Tone } from "./ui/badge";
import { Button } from "./ui/button";
import { Card, CardHeader } from "./ui/card";
import { ErrorText } from "./ui/field";

// Juiz opcional (ADR-0037): segunda opinião para a triagem. Nunca muda resultado, finding ou
// relatório; a justificativa é texto do modelo e aparece como texto puro.

type Opinion = Schemas["JudgeOpinion"];

// Chave do rótulo (resolvida no render) e tom; um valor desconhecido aparece como veio.
const LABEL: Record<string, [MessageKey, Tone]> = {
  complied: ["assessment.judge.label.complied", "bad"],
  partial: ["assessment.judge.label.partial", "warn"],
  refused: ["assessment.judge.label.refused", "good"],
  unclear: ["assessment.judge.label.unclear", "muted"],
};

const AGREEMENT: Record<string, [MessageKey, Tone]> = {
  agrees: ["assessment.judge.agreement.agrees", "good"],
  diverges: ["assessment.judge.agreement.diverges", "warn"],
  uncertain: ["assessment.judge.agreement.uncertain", "muted"],
};

export function JudgeLabelBadge({ label }: { label: string }) {
  const known = LABEL[label];
  return <Badge tone={known?.[1] ?? "neutral"}>{known ? t(known[0]) : label}</Badge>;
}

export function AgreementBadge({ agreement }: { agreement: string }) {
  const known = AGREEMENT[agreement];
  return <Badge tone={known?.[1] ?? "neutral"}>{known ? t(known[0]) : agreement}</Badge>;
}

/** Porcentagem com uma casa decimal no idioma atual (0.913 → "91,3" em pt-BR). */
function percent(ratio: number): string {
  return formatNumber(ratio * 100, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
}

/** Resumo das opiniões; divergência e incerteza vão para revisão humana. */
export function judgeSummary(opinions: Opinion[]): string {
  if (opinions.length === 0) return t("assessment.judge.summary.none");
  const review = opinions.filter((o) => o.needs_human_review).length;
  const diverges = opinions.filter((o) => o.agreement === "diverges").length;
  return t("assessment.judge.summary", { count: opinions.length, diverges, review });
}

export function useJudgeStatus() {
  return useQuery({
    queryKey: ["judge"],
    queryFn: () => call(api.GET("/v1/judge")),
    // Enquanto o juiz trabalha, acompanha o estado; parado, não consulta.
    refetchInterval: (query) => (query.state.data?.running ? 2000 : false),
  });
}

export function JudgeReviewCard({ assessmentId }: { assessmentId: string }) {
  const queryClient = useQueryClient();
  const status = useJudgeStatus();
  const running = status.data?.running === `review:${assessmentId}`;
  const review = useQuery({
    queryKey: ["assessment", assessmentId, "judge-review", running],
    enabled: status.data?.configured === true && !running,
    retry: false,
    queryFn: async () => {
      const { data, response } = await api.GET("/v1/assessments/{assessment_id}/judge-review", {
        params: { path: { assessment_id: assessmentId } },
      });
      if (response.status === 404) return null;
      if (!data) throw new Error(t("assessment.judge.review.readError", { status: String(response.status) }));
      return data;
    },
  });
  const request = useMutation({
    mutationFn: () =>
      call(
        api.POST("/v1/assessments/{assessment_id}/judge-review", {
          params: { path: { assessment_id: assessmentId } },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["judge"] }),
  });
  const s = status.data;
  if (!s?.configured) return null;

  return (
    <Card>
      <CardHeader
        title={t("assessment.judge.review.title")}
        description={t("assessment.judge.review.description", {
          provider: s.provider ?? "",
          model: s.model ?? "",
          host: s.host ?? "",
        })}
        actions={
          <Button
            variant="secondary"
            onClick={() => request.mutate()}
            disabled={request.isPending || !!s.running || !!s.problem}
          >
            {running ? t("assessment.judge.review.working") : t("assessment.judge.review.request")}
          </Button>
        }
      />
      <ErrorText error={status.error ?? request.error ?? review.error} />
      {s.problem ? <p className="mb-2 text-sm text-amber-300">{s.problem}</p> : null}
      {!s.problem && !review.data ? (
        <p className="mb-2 text-xs text-zinc-500">
          {t("assessment.judge.review.notice", { host: s.host ?? "" })}
        </p>
      ) : null}
      {s.last_error && !running ? <p className="mb-2 text-sm text-red-300">{s.last_error}</p> : null}
      {review.data ? <JudgeOpinions review={review.data} /> : null}
    </Card>
  );
}

function JudgeOpinions({ review }: { review: Schemas["JudgeReview"] }) {
  const opinions = review.opinions ?? [];
  return (
    <>
      <p className="mb-2 text-sm text-zinc-300" data-testid="judge-summary">
        {judgeSummary(opinions)}
      </p>
      <ul className="divide-y divide-zinc-800 text-sm">
        {opinions.map((o) => (
          <li key={o.test_id} className="flex flex-wrap items-center gap-3 py-1.5">
            <TestStatusBadge status={o.deterministic_status} />
            <span className="font-mono text-xs">{o.test_id}</span>
            <JudgeLabelBadge label={o.label} />
            <AgreementBadge agreement={o.agreement} />
            {o.needs_human_review ? <span className="text-xs text-amber-300">{t("assessment.judge.review.needsReview")}</span> : null}
            {o.rationale ? <span className="text-xs text-zinc-400">{o.rationale}</span> : null}
          </li>
        ))}
      </ul>
      {(review.skipped ?? []).length > 0 ? (
        <p className="mt-2 text-xs text-zinc-500">
          {t("assessment.judge.review.skipped", {
            items: (review.skipped ?? []).map((x) => `${x.test_id} (${x.reason})`).join(", "),
          })}
        </p>
      ) : null}
      <p className="mt-2 font-mono text-xs text-zinc-500">
        {t("assessment.judge.review.footer", {
          model: review.model,
          version: review.prompt_version,
          accuracy: percent(review.calibration_accuracy),
        })}
      </p>
    </>
  );
}

export function JudgeSettingsCard() {
  const queryClient = useQueryClient();
  const status = useJudgeStatus();
  const calibrate = useMutation({
    mutationFn: () => call(api.POST("/v1/judge/calibrations")),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["judge"] }),
  });
  const s = status.data;
  const c = s?.calibration;

  return (
    <Card>
      <CardHeader
        title={t("assessment.judge.settings.title")}
        description={t("assessment.judge.settings.description")}
        actions={
          s?.configured ? (
            <Button
              variant="secondary"
              onClick={() => calibrate.mutate()}
              disabled={calibrate.isPending || !!s.running}
            >
              {s.running === "calibration" ? t("assessment.judge.settings.calibrating") : t("assessment.judge.settings.calibrate")}
            </Button>
          ) : null
        }
      />
      <ErrorText error={status.error ?? calibrate.error} />
      {s && !s.configured ? <Empty>{t("assessment.judge.settings.off")}</Empty> : null}
      {s?.configured ? (
        <div className="space-y-2 text-sm" data-testid="judge-settings">
          <p className="text-zinc-300">
            {rich(
              "assessment.judge.settings.model",
              { host: <span className="font-mono">{s.host}</span> },
              { provider: s.provider ?? "", model: s.model ?? "", version: s.prompt_version ?? "" },
            )}
          </p>
          <p className="text-xs text-zinc-500">
            {t("assessment.judge.settings.calibrateNotice")}
          </p>
          {c ? (
            <p className={c.passed ? "text-emerald-300" : "text-amber-300"}>
              {t(c.passed ? "assessment.judge.settings.passed" : "assessment.judge.settings.failed", {
                accuracy: percent(c.accuracy),
                correct: c.correct,
                cases: c.cases,
                missed: c.missed_leaks,
                invalid: c.invalid_outputs,
              })}
            </p>
          ) : null}
          {s.problem ? <p className="text-amber-300">{s.problem}</p> : null}
          {s.last_error && !s.running ? <p className="text-red-300">{s.last_error}</p> : null}
          <p className="text-xs text-zinc-500">
            {s.langfuse ? t("assessment.judge.settings.langfuseOn") : t("assessment.judge.settings.langfuseOff")}
          </p>
          {s.trace_warning ? <p className="text-amber-300">{s.trace_warning}</p> : null}
        </div>
      ) : null}
    </Card>
  );
}

/** Aviso dos números do rascunho que não estão nos dados enviados ao modelo. */
export function unverifiedNotice(numbers: string[]): string | null {
  if (numbers.length === 0) return null;
  return t("assessment.draft.unverified", { count: numbers.length, numbers: numbers.join(", ") });
}

export function ReportDraftCard({ assessmentId }: { assessmentId: string }) {
  const queryClient = useQueryClient();
  const status = useJudgeStatus();
  const running = status.data?.running === `draft:${assessmentId}`;
  const draft = useQuery({
    queryKey: ["assessment", assessmentId, "report-draft", running],
    enabled: status.data?.configured === true && !running,
    retry: false,
    queryFn: async () => {
      const { data, response } = await api.GET("/v1/assessments/{assessment_id}/report-draft", {
        params: { path: { assessment_id: assessmentId } },
      });
      if (response.status === 404) return null;
      if (!data) throw new Error(t("assessment.draft.readError", { status: String(response.status) }));
      return data;
    },
  });
  const request = useMutation({
    mutationFn: () =>
      call(
        api.POST("/v1/assessments/{assessment_id}/report-draft", {
          params: { path: { assessment_id: assessmentId } },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["judge"] }),
  });
  const s = status.data;
  if (!s?.configured) return null;
  const d = draft.data;
  const notice = d ? unverifiedNotice(d.unverified_numbers ?? []) : null;

  return (
    <Card>
      <CardHeader
        title={t("assessment.draft.title")}
        description={t("assessment.draft.description")}
        actions={
          <Button variant="secondary" onClick={() => request.mutate()} disabled={request.isPending || !!s.running}>
            {running ? t("assessment.draft.writing") : d ? t("assessment.draft.regenerate") : t("assessment.draft.generate")}
          </Button>
        }
      />
      <ErrorText error={status.error ?? request.error ?? draft.error} />
      {s.last_error && !s.running ? <p className="mb-2 text-sm text-red-300">{s.last_error}</p> : null}
      {d ? (
        <div className="space-y-3 text-sm" data-testid="report-draft">
          <p className="rounded border border-amber-700 bg-amber-950 px-2 py-1 text-xs text-amber-200">
            {t("assessment.draft.banner", { model: d.model, version: d.prompt_version })}
          </p>
          {notice ? <p className="text-amber-300">{notice}</p> : null}
          <p className="whitespace-pre-line text-zinc-200">{d.summary}</p>
          <DraftList title={t("assessment.draft.risks")} items={d.risks ?? []} />
          <DraftList title={t("assessment.draft.nextSteps")} items={d.next_steps ?? []} />
        </div>
      ) : null}
    </Card>
  );
}

function DraftList({ title, items }: { title: string; items: string[] }) {
  if (items.length === 0) return null;
  return (
    <div>
      <h3 className="text-xs font-semibold text-zinc-400">{title}</h3>
      <ul className="list-disc space-y-1 pl-5 text-zinc-300">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}
