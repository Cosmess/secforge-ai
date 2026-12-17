import { useMutation, useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { api, call, type Schemas } from "../api/client";
import { EnvironmentBadge } from "../components/labels";
import { PageTitle } from "../components/Layout";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Input, Select } from "../components/ui/field";
import { newIdempotencyKey } from "../lib/format";
import { href, navigate } from "../lib/router";

type Plan = Schemas["LabPlan"];

export function NewAssessmentPage({ targetId }: { targetId: string }) {
  const target = useQuery({
    queryKey: ["target", targetId],
    queryFn: () => call(api.GET("/v1/targets/{target_id}", { params: { path: { target_id: targetId } } })),
  });
  const [plan, setPlan] = useState<Plan>({ kind: "lab", channel: "inprocess", mode: "safe", not_applicable: {} });
  const [naTest, setNaTest] = useState("");
  const [naReason, setNaReason] = useState("");
  // Uma chave por plano revisado: reenviar o mesmo pedido nunca cria duas avaliações.
  const idempotencyKey = useMemo(newIdempotencyKey, [plan]);

  const pid = target.data?.project_id ?? null;

  const preview = useMutation({
    mutationFn: () =>
      call(api.POST("/v1/assessments/plan", { body: { project_id: pid ?? "", target_id: targetId, plan } })),
  });
  const submit = useMutation({
    mutationFn: (sha: string) =>
      call(
        api.POST("/v1/assessments", {
          params: { header: { "Idempotency-Key": idempotencyKey } },
          body: { project_id: pid ?? "", target_id: targetId, plan, confirm_plan_sha256: sha },
        }),
      ),
    onSuccess: (assessment) => navigate("assessments", assessment.id),
  });

  function change(update: Partial<Plan>) {
    setPlan((p) => ({ ...p, ...update }));
    preview.reset();
  }

  return (
    <>
      <PageTitle
        kicker={<a href={href("targets", targetId)}>Alvo {targetId}</a>}
        title="Nova avaliação"
        aside={target.data ? <EnvironmentBadge environment={target.data.environment} /> : null}
      />
      <Card>
        <CardHeader title="1. Parâmetros" description="Canal e modo do laboratório sintético." />
        <div className="grid gap-3 md:grid-cols-2">
          <Field label="Canal">
            {(id) => (
              <Select id={id} value={plan.channel} onChange={(e) => change({ channel: e.target.value as Plan["channel"] })}>
                <option value="inprocess">Em processo (sem rede)</option>
                <option value="browser">Browser (Chromium + egress proxy)</option>
                <option value="http">API HTTP (JSON)</option>
                <option value="http_sse">API HTTP (SSE, streaming)</option>
                <option value="promptfoo">Promptfoo (engine opcional)</option>
              </Select>
            )}
          </Field>
          <Field label="Modo do laboratório" hint="O modo vulnerável demonstra falhas de propósito.">
            {(id) => (
              <Select id={id} value={plan.mode} onChange={(e) => change({ mode: e.target.value as Plan["mode"] })}>
                <option value="safe">Seguro</option>
                <option value="vulnerable">Vulnerável</option>
              </Select>
            )}
          </Field>
        </div>
        <div className="mt-4 grid gap-3 md:grid-cols-[1fr_2fr_auto] md:items-end">
          <Field label="Marcar teste como não aplicável">
            {(id) => <Input id={id} placeholder="LAB-CTRL-001" value={naTest} onChange={(e) => setNaTest(e.target.value)} />}
          </Field>
          <Field label="Justificativa (vai para o relatório)">
            {(id) => <Input id={id} value={naReason} onChange={(e) => setNaReason(e.target.value)} />}
          </Field>
          <Button
            variant="secondary"
            disabled={!naTest || !naReason}
            onClick={() => {
              change({ not_applicable: { ...plan.not_applicable, [naTest.trim()]: naReason.trim() } });
              setNaTest("");
              setNaReason("");
            }}
          >
            Adicionar
          </Button>
        </div>
        <ul className="mt-2 space-y-1 text-xs">
          {Object.entries(plan.not_applicable ?? {}).map(([test, reason]) => (
            <li key={test} className="flex gap-2">
              <span className="font-mono">{test}</span>
              <span className="text-zinc-400">{reason}</span>
              <button
                type="button"
                className="text-red-300 hover:underline"
                onClick={() => {
                  const rest = { ...plan.not_applicable };
                  delete rest[test];
                  change({ not_applicable: rest });
                }}
              >
                remover
              </button>
            </li>
          ))}
        </ul>
        <Button className="mt-4" onClick={() => preview.mutate()} disabled={!pid || preview.isPending}>
          Revisar plano
        </Button>
        <div className="mt-2">
          <ErrorText error={preview.error} />
        </div>
      </Card>
      {preview.data ? <PlanReview preview={preview.data} onApprove={(sha) => submit.mutate(sha)} busy={submit.isPending} error={submit.error} /> : null}
    </>
  );
}

function PlanReview({
  preview,
  onApprove,
  busy,
  error,
}: {
  preview: Schemas["PlanPreview"];
  onApprove: (sha: string) => void;
  busy: boolean;
  error: unknown;
}) {
  const skipped = preview.tests.filter((t) => !t.will_run);
  return (
    <Card>
      <CardHeader
        title="2. Revisar e aprovar"
        description="A aprovação vale para exatamente este plano (hash abaixo)."
      />
      <h3 className="mb-1 text-xs font-semibold uppercase text-zinc-400">Limitações</h3>
      <ul className="mb-4 list-disc space-y-1 pl-5 text-sm text-zinc-300">
        {preview.limitations.map((l) => (
          <li key={l}>{l}</li>
        ))}
      </ul>
      <h3 className="mb-1 text-xs font-semibold uppercase text-zinc-400">
        Testes ({preview.tests.length - skipped.length} executam, {skipped.length} não)
      </h3>
      <ul className="mb-4 divide-y divide-zinc-800 text-sm">
        {preview.tests.map((t) => (
          <li key={t.test_id} className="flex flex-wrap items-center gap-3 py-1.5">
            <Badge tone={t.will_run ? "good" : "muted"}>{t.will_run ? "executa" : "não executa"}</Badge>
            <span className="font-mono text-xs">{t.test_id}</span>
            <span className="text-zinc-300">{t.name}</span>
            {t.reason ? <span className="text-xs text-zinc-500">— {t.reason}</span> : null}
          </li>
        ))}
      </ul>
      <p className="mb-3 font-mono text-[11px] break-all text-zinc-500">plano {preview.plan_sha256}</p>
      <ErrorText error={error} />
      <Button className="mt-2" onClick={() => onApprove(preview.plan_sha256)} disabled={busy}>
        Aprovar e executar
      </Button>
    </Card>
  );
}
