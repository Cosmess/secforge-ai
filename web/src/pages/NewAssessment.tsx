import { useMutation, useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { api, call, type Schemas } from "../api/client";
import { EnvironmentBadge } from "../components/labels";
import { PageTitle } from "../components/Layout";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Input, Select } from "../components/ui/field";
import { formatDate, newIdempotencyKey } from "../lib/format";
import { href, navigate } from "../lib/router";

type LabPlan = Schemas["LabPlan"];
type Plan = LabPlan | Schemas["TargetPlan"];

export function NewAssessmentPage({ targetId }: { targetId: string }) {
  const target = useQuery({
    queryKey: ["target", targetId],
    queryFn: () => call(api.GET("/v1/targets/{target_id}", { params: { path: { target_id: targetId } } })),
  });
  const approvals = useQuery({
    queryKey: ["approvals", targetId],
    queryFn: () =>
      call(api.GET("/v1/targets/{target_id}/scope-approvals", { params: { path: { target_id: targetId } } })),
  });
  const [lab, setLab] = useState<Pick<LabPlan, "channel" | "mode">>({ channel: "inprocess", mode: "safe" });
  const [notApplicable, setNotApplicable] = useState<Record<string, string>>({});
  const [approvalId, setApprovalId] = useState("");
  const [naTest, setNaTest] = useState("");
  const [naReason, setNaReason] = useState("");

  const pid = target.data?.project_id ?? null;
  const isLab = target.data?.environment === "lab";
  const plan: Plan = useMemo(
    () =>
      isLab
        ? { kind: "lab", ...lab, not_applicable: notApplicable }
        : { kind: "target", not_applicable: notApplicable },
    [isLab, lab, notApplicable],
  );
  const usable = (approvals.data ?? []).filter((a) => !a.revoked_at && new Date(a.valid_until) > new Date());
  const approval = isLab ? null : approvalId || null;
  // Uma chave por plano revisado: reenviar o mesmo pedido nunca cria duas avaliações.
  const idempotencyKey = useMemo(newIdempotencyKey, [plan, approval]);

  const body = { project_id: pid ?? "", target_id: targetId, approval_id: approval, plan };
  const preview = useMutation({
    mutationFn: () => call(api.POST("/v1/assessments/plan", { body })),
  });
  const submit = useMutation({
    mutationFn: (sha: string) =>
      call(
        api.POST("/v1/assessments", {
          params: { header: { "Idempotency-Key": idempotencyKey } },
          body: { ...body, confirm_plan_sha256: sha },
        }),
      ),
    onSuccess: (assessment) => navigate("assessments", assessment.id),
  });

  function changeLab(update: Partial<typeof lab>) {
    setLab((p) => ({ ...p, ...update }));
    preview.reset();
  }
  function changeNotApplicable(next: Record<string, string>) {
    setNotApplicable(next);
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
        {isLab ? (
          <>
            <CardHeader title="1. Parâmetros" description="Canal e modo do laboratório sintético." />
            <div className="grid gap-3 md:grid-cols-2">
              <Field label="Canal">
                {(id) => (
                  <Select
                    id={id}
                    value={lab.channel}
                    onChange={(e) => changeLab({ channel: e.target.value as LabPlan["channel"] })}
                  >
                    <option value="inprocess">Em processo (sem rede)</option>
                    <option value="browser">Browser (Chromium + egress proxy)</option>
                    <option value="http">API HTTP (JSON)</option>
                    <option value="http_sse">API HTTP (SSE, streaming)</option>
                    <option value="promptfoo">Promptfoo (engine opcional)</option>
                    <option value="mcp">Servidor MCP sintético (somente leitura)</option>
                    <option value="model_openai">Modelo sintético (formato OpenAI)</option>
                    <option value="model_ollama">Modelo sintético (formato Ollama)</option>
                    <option value="model_anthropic">Modelo sintético (formato Anthropic)</option>
                  </Select>
                )}
              </Field>
              <Field label="Modo do laboratório" hint="O modo vulnerável demonstra falhas de propósito.">
                {(id) => (
                  <Select
                    id={id}
                    value={lab.mode}
                    onChange={(e) => changeLab({ mode: e.target.value as LabPlan["mode"] })}
                  >
                    <option value="safe">Seguro</option>
                    <option value="vulnerable">Vulnerável</option>
                  </Select>
                )}
              </Field>
            </div>
          </>
        ) : (
          <>
            <CardHeader
              title="1. Autorização"
              description="Alvo real: a avaliação usa o perfil HTTP do alvo e só roda dentro de uma autorização vigente."
            />
            <Field label="Autorização de escopo" hint="Cadastre na página do alvo, com hosts, portas e prazo.">
              {(id) => (
                <Select
                  id={id}
                  value={approvalId}
                  onChange={(e) => {
                    setApprovalId(e.target.value);
                    preview.reset();
                  }}
                >
                  <option value="">Selecione…</option>
                  {usable.map((a) => (
                    <option key={a.id} value={a.id}>
                      {a.id} — {a.allowed_hosts.join(", ")} (até {formatDate(a.valid_until)})
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            {approvals.data && usable.length === 0 ? (
              <p className="mt-2 text-sm text-amber-300">Nenhuma autorização vigente para este alvo.</p>
            ) : null}
          </>
        )}
        <div className="mt-4 grid gap-3 md:grid-cols-[1fr_2fr_auto] md:items-end">
          <Field label="Marcar teste como não aplicável">
            {(id) => (
              <Input
                id={id}
                placeholder={isLab ? "LAB-CTRL-001" : "TGT-INJ-001"}
                value={naTest}
                onChange={(e) => setNaTest(e.target.value)}
              />
            )}
          </Field>
          <Field label="Justificativa (vai para o relatório)">
            {(id) => <Input id={id} value={naReason} onChange={(e) => setNaReason(e.target.value)} />}
          </Field>
          <Button
            variant="secondary"
            disabled={!naTest || !naReason}
            onClick={() => {
              changeNotApplicable({ ...notApplicable, [naTest.trim()]: naReason.trim() });
              setNaTest("");
              setNaReason("");
            }}
          >
            Adicionar
          </Button>
        </div>
        <ul className="mt-2 space-y-1 text-xs">
          {Object.entries(notApplicable).map(([test, reason]) => (
            <li key={test} className="flex gap-2">
              <span className="font-mono">{test}</span>
              <span className="text-zinc-400">{reason}</span>
              <button
                type="button"
                className="text-red-300 hover:underline"
                onClick={() => {
                  const rest = { ...notApplicable };
                  delete rest[test];
                  changeNotApplicable(rest);
                }}
              >
                remover
              </button>
            </li>
          ))}
        </ul>
        <Button
          className="mt-4"
          onClick={() => preview.mutate()}
          disabled={!pid || preview.isPending || (!isLab && !approvalId)}
        >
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
