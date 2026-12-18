import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useState } from "react";

import { api, call, download, type Schemas } from "../api/client";
import { JudgeReviewCard, ReportDraftCard } from "../components/Judge";
import {
  AssessmentStateBadge,
  assessmentStateLabel,
  FINAL_ASSESSMENT_STATES,
  FindingStateBadge,
  SeverityBadge,
  TEST_STATUSES,
  TestStatusBadge,
  testStatusLabel,
} from "../components/labels";
import { Empty, PageTitle } from "../components/Layout";
import { Button } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Select } from "../components/ui/field";
import { rich, t } from "../i18n";
import { formatDate } from "../lib/format";
import { href } from "../lib/router";
import { useAssessmentEvents } from "../lib/useAssessmentEvents";

export function AssessmentPage({ id }: { id: string }) {
  const queryClient = useQueryClient();
  const assessment = useQuery({
    queryKey: ["assessment", id],
    queryFn: () => call(api.GET("/v1/assessments/{assessment_id}", { params: { path: { assessment_id: id } } })),
  });
  const state = assessment.data?.state;
  const final = state ? FINAL_ASSESSMENT_STATES.includes(state) : false;
  const events = useAssessmentEvents(id, !!state && !final);
  const report = useQuery({
    queryKey: ["assessment", id, "report"],
    enabled: state === "completed" || state === "partial",
    queryFn: () =>
      call(api.GET("/v1/assessments/{assessment_id}/report", { params: { path: { assessment_id: id } } })),
  });
  const cancel = useMutation({
    mutationFn: () =>
      call(api.POST("/v1/assessments/{assessment_id}/cancel", { params: { path: { assessment_id: id } } })),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ["assessment", id] }),
  });
  const a = assessment.data;
  const current = [...events].reverse().find((e) => e.type === "test.started");
  const done = events.filter((e) => e.type === "test.finished").length;

  return (
    <>
      <PageTitle
        kicker={
          a ? (
            <a href={href("targets", a.target_id)}>{t("assessment.kicker.target", { id: a.target_id })}</a>
          ) : (
            t("assessment.kicker.assessment")
          )
        }
        title={<span className="font-mono">{id}</span>}
        aside={
          <div className="flex items-center gap-2">
            {state ? <AssessmentStateBadge state={state} /> : null}
            {state && ["planned", "queued", "running"].includes(state) ? (
              <Button variant="danger" onClick={() => cancel.mutate()} disabled={cancel.isPending}>
                {t("assessment.page.cancel")}
              </Button>
            ) : null}
          </div>
        }
      />
      <ErrorText error={assessment.error ?? cancel.error} />
      {a ? (
        <Card>
          <dl className="grid gap-2 text-sm md:grid-cols-5">
            <Meta label={t("assessment.page.created")} value={formatDate(a.created_at)} />
            <Meta label={t("assessment.page.queued")} value={formatDate(a.queued_at)} />
            <Meta label={t("assessment.page.started")} value={formatDate(a.started_at)} />
            <Meta label={t("assessment.page.cancelRequested")} value={formatDate(a.cancel_requested_at)} />
            <Meta label={t("assessment.page.finished")} value={formatDate(a.finished_at)} />
          </dl>
          <p className="mt-3 font-mono text-xs text-zinc-500">
            {t("assessment.page.plan", {
              channel: String(a.plan.channel),
              mode: String(a.plan.mode),
              sha: a.plan_sha256.slice(0, 16),
            })}
          </p>
          {a.error ? <p className="mt-2 text-sm text-red-300">{a.error}</p> : null}
          {state === "cancelling" ? (
            <p className="mt-2 text-sm text-amber-300">
              {t("assessment.page.cancelling")}
            </p>
          ) : null}
        </Card>
      ) : null}
      {!final && state ? (
        <Card aria-live="polite">
          <CardHeader title={t("assessment.live.title")} description={t("assessment.live.done", { count: done })} />
          <p className="text-sm text-zinc-300">
            {current
              ? rich("assessment.live.running", { test: <span className="font-mono">{current.test_id}</span> })
              : t("assessment.live.waiting")}
          </p>
          <ol className="mt-3 max-h-48 space-y-0.5 overflow-auto font-mono text-xs text-zinc-400">
            {events
              .filter((e) => e.type === "test.finished")
              .map((e) => (
                <li key={`${e.test_id}-${e.status}`}>
                  {e.test_id} → {e.status}
                </li>
              ))}
          </ol>
        </Card>
      ) : null}
      {report.data ? <ReportView report={report.data} assessmentId={id} /> : null}
      {report.data ? <JudgeReviewCard assessmentId={id} /> : null}
      {report.data ? <ReportDraftCard assessmentId={id} /> : null}
      {final && !report.data && state !== "completed" && state !== "partial" ? (
        <Empty>{t("assessment.page.noReport", { state: assessmentStateLabel(state ?? "") })}</Empty>
      ) : null}
    </>
  );
}

function Meta({ label, value }: { label: string; value: string }) {
  return (
    <div>
      <dt className="text-xs text-zinc-500">{label}</dt>
      <dd className="text-zinc-200">{value}</dd>
    </div>
  );
}

function ReportView({ report, assessmentId }: { report: Schemas["AssessmentReport"]; assessmentId: string }) {
  const [filter, setFilter] = useState("all");
  const findings = useQuery({
    queryKey: ["assessment", assessmentId, "findings"],
    queryFn: () =>
      call(
        api.GET("/v1/assessments/{assessment_id}/findings", {
          params: { path: { assessment_id: assessmentId } },
        }),
      ),
  });
  const s = report.summary;
  const results = (report.results ?? []).filter((r) => filter === "all" || r.status === filter);
  const base = `/v1/assessments/${encodeURIComponent(assessmentId)}`;

  return (
    <>
      {/* Limitações e cobertura vêm antes de qualquer resultado (SPEC §12). */}
      <Card>
        <CardHeader title={t("assessment.limitations")} />
        <ul className="list-disc space-y-1 pl-5 text-sm text-zinc-300">
          {report.limitations.map((l) => (
            <li key={l}>{l}</li>
          ))}
        </ul>
      </Card>
      <Card>
        <CardHeader
          title={t("assessment.coverage.title")}
          description={t("assessment.coverage.description")}
        />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-sm">
            <thead className="text-xs text-zinc-500">
              <tr>
                <th className="py-1 pr-3 font-medium">{t("assessment.coverage.edition")}</th>
                <th className="py-1 pr-3 font-medium">{t("assessment.coverage.category")}</th>
                <th className="py-1 pr-3 font-medium">{t("assessment.coverage.tests")}</th>
                <th className="py-1 pr-3 font-medium">{t("assessment.coverage.passed")}</th>
                <th className="py-1 pr-3 font-medium">{t("assessment.coverage.failed")}</th>
                <th className="py-1 font-medium">{t("assessment.coverage.other")}</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800">
              {(report.coverage ?? []).map((c) => (
                <tr key={`${c.framework}-${c.edition}-${c.category}`}>
                  <td className="py-1 pr-3 font-mono text-xs">{c.edition}</td>
                  <td className="py-1 pr-3">
                    <span className="font-mono text-xs text-zinc-400">{c.category}</span> {c.name}
                  </td>
                  <td className="py-1 pr-3">{(c.test_ids ?? []).length || <span className="text-zinc-500">{t("assessment.coverage.gap")}</span>}</td>
                  <td className="py-1 pr-3">{c.passed}</td>
                  <td className="py-1 pr-3">{c.failed}</td>
                  <td className="py-1">{(c.inconclusive ?? 0) + (c.not_tested ?? 0) + (c.not_applicable ?? 0)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <Card>
        <CardHeader
          title={t("assessment.results.title")}
          description={t("assessment.results.description")}
          actions={
            <>
              <Button variant="secondary" onClick={() => void download(`${base}/report`, `${assessmentId}.json`)}>
                JSON
              </Button>
              <Button variant="secondary" onClick={() => void download(`${base}/report.md`, `${assessmentId}.md`)}>
                Markdown
              </Button>
            </>
          }
        />
        <div className="mb-3 flex flex-wrap gap-4 font-mono text-sm">
          <Counter label={t("assessment.results.passed")} value={s.passed} />
          <Counter label={t("assessment.results.failed")} value={s.failed} />
          <Counter label={t("assessment.results.inconclusive")} value={s.inconclusive} />
          <Counter label={t("assessment.results.notTested")} value={s.not_tested} />
          <Counter label={t("assessment.results.notApplicable")} value={s.not_applicable} />
        </div>
        <label className="mb-2 flex items-center gap-2 text-xs text-zinc-400">
          {t("assessment.results.filter")}
          <Select className="w-48" value={filter} onChange={(e) => setFilter(e.target.value)}>
            <option value="all">{t("assessment.results.all")}</option>
            {TEST_STATUSES.map((st) => (
              <option key={st} value={st}>
                {testStatusLabel(st)}
              </option>
            ))}
          </Select>
        </label>
        <ul className="divide-y divide-zinc-800 text-sm">
          {results.map((r) => (
            <li key={r.test_id} className="flex flex-wrap items-center gap-3 py-1.5">
              <TestStatusBadge status={r.status} />
              <span className="font-mono text-xs">{r.test_id}</span>
              {r.repetitions && r.repetitions > 1 ? (
                <span className="text-xs text-zinc-400">
                  {t("assessment.results.repetitions", { failures: r.failures ?? 0, repetitions: r.repetitions })}
                </span>
              ) : null}
              {r.reason ? <span className="text-xs text-zinc-500">{r.reason}</span> : null}
            </li>
          ))}
        </ul>
      </Card>
      <Card>
        <CardHeader
          title={t("assessment.findings.title", { count: findings.data?.total ?? 0 })}
          description={t("assessment.findings.description")}
        />
        {findings.data?.total === 0 ? <Empty>{t("assessment.findings.empty")}</Empty> : null}
        <ul className="divide-y divide-zinc-800 text-sm">
          {findings.data?.items.map((f) => (
            <li key={f.id} className="flex flex-wrap items-center gap-3 py-2">
              <FindingStateBadge state={f.state} />
              <SeverityBadge severity={f.severity} />
              <a className="text-emerald-400 hover:underline" href={href("findings", f.id)}>
                {f.title}
              </a>
              <span className="font-mono text-xs text-zinc-500">
                {f.category.framework} {f.category.edition} {f.category.category}
              </span>
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}

function Counter({ label, value }: { label: string; value: number | undefined }) {
  return (
    <span>
      <span className="text-lg text-zinc-50">{value ?? 0}</span> <span className="text-xs text-zinc-500">{label}</span>
    </span>
  );
}
