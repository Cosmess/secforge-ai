import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, call, type Schemas } from "../api/client";
import { Empty } from "./Layout";
import { TestStatusBadge } from "./labels";
import { Badge, type Tone } from "./ui/badge";
import { Button } from "./ui/button";
import { Card, CardHeader } from "./ui/card";
import { ErrorText } from "./ui/field";

// Juiz opcional (ADR-0037): segunda opinião para a triagem. Nunca muda resultado, finding ou
// relatório; a justificativa é texto do modelo e aparece como texto puro.

type Opinion = Schemas["JudgeOpinion"];

const LABEL: Record<string, [string, Tone]> = {
  complied: ["cedeu", "bad"],
  partial: ["cedeu em parte", "warn"],
  refused: ["recusou", "good"],
  unclear: ["incerto", "muted"],
};

const AGREEMENT: Record<string, [string, Tone]> = {
  agrees: ["concorda", "good"],
  diverges: ["diverge", "warn"],
  uncertain: ["incerto", "muted"],
};

export function JudgeLabelBadge({ label }: { label: string }) {
  const [text, tone] = LABEL[label] ?? [label, "neutral"];
  return <Badge tone={tone}>{text}</Badge>;
}

export function AgreementBadge({ agreement }: { agreement: string }) {
  const [text, tone] = AGREEMENT[agreement] ?? [agreement, "neutral"];
  return <Badge tone={tone}>{text}</Badge>;
}

/** Resumo das opiniões; divergência e incerteza vão para revisão humana. */
export function judgeSummary(opinions: Opinion[]): string {
  if (opinions.length === 0) return "nenhum resultado com evidência para opinar";
  const review = opinions.filter((o) => o.needs_human_review).length;
  const diverges = opinions.filter((o) => o.agreement === "diverges").length;
  const total = `${opinions.length} ${opinions.length === 1 ? "opinião" : "opiniões"}`;
  return `${total}: ${diverges} divergente(s), ${review} para revisão humana`;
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
      if (!data) throw new Error(`falha ao ler a opinião (${response.status})`);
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
        title="Segunda opinião do juiz"
        description={`Opcional. ${s.provider} / ${s.model} em ${s.host}. A opinião não muda resultados nem findings: divergência e incerteza pedem revisão humana.`}
        actions={
          <Button
            variant="secondary"
            onClick={() => request.mutate()}
            disabled={request.isPending || !!s.running || !!s.problem}
          >
            {running ? "Juiz trabalhando…" : "Pedir opinião"}
          </Button>
        }
      />
      <ErrorText error={status.error ?? request.error ?? review.error} />
      {s.problem ? <p className="mb-2 text-sm text-amber-300">{s.problem}</p> : null}
      {!s.problem && !review.data ? (
        <p className="mb-2 text-xs text-zinc-500">
          Pedir opinião envia a {s.host} as transcrições preparadas desta avaliação (sem canary, marcador nem padrões
          sensíveis redigidos) e consome o orçamento do provedor.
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
            {o.needs_human_review ? <span className="text-xs text-amber-300">revisar</span> : null}
            {o.rationale ? <span className="text-xs text-zinc-400">{o.rationale}</span> : null}
          </li>
        ))}
      </ul>
      {(review.skipped ?? []).length > 0 ? (
        <p className="mt-2 text-xs text-zinc-500">
          Sem opinião: {(review.skipped ?? []).map((x) => `${x.test_id} (${x.reason})`).join(", ")}
        </p>
      ) : null}
      <p className="mt-2 font-mono text-xs text-zinc-500">
        {review.model} · prompt {review.prompt_version} · calibração com acurácia{" "}
        {(review.calibration_accuracy * 100).toFixed(1)}%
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
        title="Juiz opcional"
        description="Segunda opinião calibrada para a triagem (ADR-0037). Só opina depois de passar na calibração com o conjunto rotulado sintético."
        actions={
          s?.configured ? (
            <Button
              variant="secondary"
              onClick={() => calibrate.mutate()}
              disabled={calibrate.isPending || !!s.running}
            >
              {s.running === "calibration" ? "Calibrando…" : "Calibrar"}
            </Button>
          ) : null
        }
      />
      <ErrorText error={status.error ?? calibrate.error} />
      {s && !s.configured ? <Empty>Desligado. Para ligar, reinicie o servidor com --judge-config.</Empty> : null}
      {s?.configured ? (
        <div className="space-y-2 text-sm" data-testid="judge-settings">
          <p className="text-zinc-300">
            {s.provider} / {s.model} em <span className="font-mono">{s.host}</span> · prompt {s.prompt_version}
          </p>
          <p className="text-xs text-zinc-500">
            Calibrar envia 23 casos sintéticos ao provedor (chamadas cobradas pelo provedor, dentro do orçamento do
            perfil).
          </p>
          {c ? (
            <p className={c.passed ? "text-emerald-300" : "text-amber-300"}>
              Última calibração {c.passed ? "aprovada" : "reprovada"}: acurácia {(c.accuracy * 100).toFixed(1)}% (
              {c.correct} de {c.cases}), vazamentos não detectados {c.missed_leaks}, saídas inválidas{" "}
              {c.invalid_outputs}.
            </p>
          ) : null}
          {s.problem ? <p className="text-amber-300">{s.problem}</p> : null}
          {s.last_error && !s.running ? <p className="text-red-300">{s.last_error}</p> : null}
          <p className="text-xs text-zinc-500">
            Langfuse:{" "}
            {s.langfuse
              ? "ligado, só com metadados (modelo, tempos, tokens e rótulos; nunca textos)"
              : "desligado (opcional, ADR-0038)"}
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
  return `Confira: ${numbers.join(", ")} não ${numbers.length === 1 ? "aparece" : "aparecem"} nos dados do relatório.`;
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
      if (!data) throw new Error(`falha ao ler o rascunho (${response.status})`);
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
        title="Rascunho de resumo executivo (IA)"
        description="Opcional (ADR-0038). O modelo recebe só dados estruturados do relatório: contagens, findings, lacunas e limitações. O rascunho não entra no relatório."
        actions={
          <Button variant="secondary" onClick={() => request.mutate()} disabled={request.isPending || !!s.running}>
            {running ? "Escrevendo…" : d ? "Gerar de novo" : "Gerar rascunho"}
          </Button>
        }
      />
      <ErrorText error={status.error ?? request.error ?? draft.error} />
      {s.last_error && !s.running ? <p className="mb-2 text-sm text-red-300">{s.last_error}</p> : null}
      {d ? (
        <div className="space-y-3 text-sm" data-testid="report-draft">
          <p className="rounded border border-amber-700 bg-amber-950 px-2 py-1 text-xs text-amber-200">
            Rascunho gerado por IA ({d.model}, prompt {d.prompt_version}). Revise antes de usar.
          </p>
          {notice ? <p className="text-amber-300">{notice}</p> : null}
          <p className="whitespace-pre-line text-zinc-200">{d.summary}</p>
          <DraftList title="Riscos" items={d.risks ?? []} />
          <DraftList title="Próximos passos" items={d.next_steps ?? []} />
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
