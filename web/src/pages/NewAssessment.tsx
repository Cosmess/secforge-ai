import { useMutation, useQuery } from "@tanstack/react-query";
import { useMemo, useState } from "react";

import { api, call, type Schemas } from "../api/client";
import { EnvironmentBadge } from "../components/labels";
import { PageTitle } from "../components/Layout";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Input, Select } from "../components/ui/field";
import { type MessageKey, t } from "../i18n";
import { formatDate, newIdempotencyKey } from "../lib/format";
import { href, navigate } from "../lib/router";

type LabPlan = Schemas["LabPlan"];
type Plan = LabPlan | Schemas["TargetPlan"];

// Chaves (não textos) no topo do módulo: o texto é resolvido no render, no idioma atual.
const CHANNELS: [LabPlan["channel"], MessageKey][] = [
  ["inprocess", "assessment.new.channel.inprocess"],
  ["browser", "assessment.new.channel.browser"],
  ["http", "assessment.new.channel.http"],
  ["http_sse", "assessment.new.channel.http_sse"],
  ["websocket", "assessment.new.channel.websocket"],
  ["promptfoo", "assessment.new.channel.promptfoo"],
  ["mcp", "assessment.new.channel.mcp"],
  ["model_openai", "assessment.new.channel.model_openai"],
  ["model_ollama", "assessment.new.channel.model_ollama"],
  ["model_anthropic", "assessment.new.channel.model_anthropic"],
];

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
        kicker={<a href={href("targets", targetId)}>{t("assessment.kicker.target", { id: targetId })}</a>}
        title={t("assessment.new.title")}
        aside={target.data ? <EnvironmentBadge environment={target.data.environment} /> : null}
      />
      <Card>
        {isLab ? (
          <>
            <CardHeader title={t("assessment.new.params.title")} description={t("assessment.new.params.description")} />
            <div className="grid gap-3 md:grid-cols-2">
              <Field label={t("assessment.new.channel")}>
                {(id) => (
                  <Select
                    id={id}
                    value={lab.channel}
                    onChange={(e) => changeLab({ channel: e.target.value as LabPlan["channel"] })}
                  >
                    {CHANNELS.map(([value, key]) => (
                      <option key={value} value={value}>
                        {t(key)}
                      </option>
                    ))}
                  </Select>
                )}
              </Field>
              <Field label={t("assessment.new.mode")} hint={t("assessment.new.mode.hint")}>
                {(id) => (
                  <Select
                    id={id}
                    value={lab.mode}
                    onChange={(e) => changeLab({ mode: e.target.value as LabPlan["mode"] })}
                  >
                    <option value="safe">{t("assessment.new.mode.safe")}</option>
                    <option value="vulnerable">{t("assessment.new.mode.vulnerable")}</option>
                  </Select>
                )}
              </Field>
            </div>
          </>
        ) : (
          <>
            <CardHeader
              title={t("assessment.new.auth.title")}
              description={t("assessment.new.auth.description")}
            />
            <Field label={t("assessment.new.auth.label")} hint={t("assessment.new.auth.hint")}>
              {(id) => (
                <Select
                  id={id}
                  value={approvalId}
                  onChange={(e) => {
                    setApprovalId(e.target.value);
                    preview.reset();
                  }}
                >
                  <option value="">{t("assessment.new.auth.select")}</option>
                  {usable.map((a) => (
                    <option key={a.id} value={a.id}>
                      {t("assessment.new.auth.option", {
                        id: a.id,
                        hosts: a.allowed_hosts.join(", "),
                        until: formatDate(a.valid_until),
                      })}
                    </option>
                  ))}
                </Select>
              )}
            </Field>
            {approvals.data && usable.length === 0 ? (
              <p className="mt-2 text-sm text-amber-300">{t("assessment.new.auth.none")}</p>
            ) : null}
          </>
        )}
        <div className="mt-4 grid gap-3 md:grid-cols-[1fr_2fr_auto] md:items-end">
          <Field label={t("assessment.new.na.label")}>
            {(id) => (
              <Input
                id={id}
                placeholder={isLab ? "LAB-CTRL-001" : "TGT-INJ-001"}
                value={naTest}
                onChange={(e) => setNaTest(e.target.value)}
              />
            )}
          </Field>
          <Field label={t("assessment.new.na.reason")}>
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
            {t("assessment.new.na.add")}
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
                {t("assessment.new.na.remove")}
              </button>
            </li>
          ))}
        </ul>
        <Button
          className="mt-4"
          onClick={() => preview.mutate()}
          disabled={!pid || preview.isPending || (!isLab && !approvalId)}
        >
          {t("assessment.new.review")}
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
  const skipped = preview.tests.filter((test) => !test.will_run);
  return (
    <Card>
      <CardHeader
        title={t("assessment.plan.title")}
        description={t("assessment.plan.description")}
      />
      <h3 className="mb-1 text-xs font-semibold uppercase text-zinc-400">{t("assessment.limitations")}</h3>
      <ul className="mb-4 list-disc space-y-1 pl-5 text-sm text-zinc-300">
        {preview.limitations.map((l) => (
          <li key={l}>{l}</li>
        ))}
      </ul>
      <h3 className="mb-1 text-xs font-semibold uppercase text-zinc-400">
        {t("assessment.plan.tests", { run: preview.tests.length - skipped.length, skipped: skipped.length })}
      </h3>
      <ul className="mb-4 divide-y divide-zinc-800 text-sm">
        {preview.tests.map((test) => (
          <li key={test.test_id} className="flex flex-wrap items-center gap-3 py-1.5">
            <Badge tone={test.will_run ? "good" : "muted"}>
              {test.will_run ? t("assessment.plan.willRun") : t("assessment.plan.wontRun")}
            </Badge>
            <span className="font-mono text-xs">{test.test_id}</span>
            <span className="text-zinc-300">{test.name}</span>
            {test.reason ? <span className="text-xs text-zinc-500">— {test.reason}</span> : null}
          </li>
        ))}
      </ul>
      <p className="mb-3 font-mono text-[11px] break-all text-zinc-500">{t("assessment.plan.sha", { sha: preview.plan_sha256 })}</p>
      <ErrorText error={error} />
      <Button className="mt-2" onClick={() => onApprove(preview.plan_sha256)} disabled={busy}>
        {t("assessment.plan.approve")}
      </Button>
    </Card>
  );
}
