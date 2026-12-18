import { useQuery } from "@tanstack/react-query";

import { api, call, type Schemas } from "../api/client";
import { type MessageKey, formatNumber, t } from "../i18n";
import { formatDate } from "../lib/format";
import { href } from "../lib/router";
import { Empty } from "./Layout";
import { TestStatusBadge } from "./labels";
import { Badge, type Tone } from "./ui/badge";
import { Card, CardHeader } from "./ui/card";
import { ErrorText } from "./ui/field";

// Chave do rótulo (resolvida no render) e tom de cada mudança.
const CHANGE: Record<Schemas["TestTrend"]["change"], [MessageKey, Tone]> = {
  regression: ["assessment.history.change.regression", "bad"],
  fixed: ["assessment.history.change.fixed", "good"],
  unchanged: ["assessment.history.change.unchanged", "muted"],
  new: ["assessment.history.change.new", "info"],
  not_comparable: ["assessment.history.change.not_comparable", "muted"],
};

function rate(value: number | null | undefined): string {
  return value == null ? "—" : formatNumber(value, { style: "percent", maximumFractionDigits: 0 });
}

// Tendência por teste entre avaliações concluídas do alvo: regressão é PASS → FAIL na mesma versão do teste.
export function TargetHistoryCard({ targetId }: { targetId: string }) {
  const history = useQuery({
    queryKey: ["history", targetId],
    queryFn: () =>
      call(api.GET("/v1/targets/{target_id}/history", { params: { path: { target_id: targetId } } })),
  });
  const h = history.data;

  return (
    <Card>
      <CardHeader
        title={t("assessment.history.title")}
        description={t("assessment.history.description")}
      />
      <ErrorText error={history.error} />
      {h && h.runs.length === 0 ? <Empty>{t("assessment.history.empty")}</Empty> : null}
      {h && h.runs.length > 0 ? (
        <>
          <p className="mb-3 text-sm text-zinc-300" data-testid="history-summary">
            {t("assessment.history.summary", {
              runs: h.runs.length,
              regressions: h.regressions.length,
              fixed: h.fixed.length,
            })}
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs" data-testid="history">
              <thead className="text-zinc-500">
                <tr>
                  <th className="py-1 pr-3 font-medium">{t("assessment.history.col.test")}</th>
                  <th className="py-1 pr-3 font-medium">{t("assessment.history.col.change")}</th>
                  <th className="py-1 pr-3 font-medium">{t("assessment.history.col.latest")}</th>
                  <th className="py-1 pr-3 font-medium">{t("assessment.history.col.previous")}</th>
                  <th className="py-1 pr-3 font-medium">{t("assessment.history.col.failedRuns")}</th>
                  <th className="py-1 font-medium">{t("assessment.history.col.failureRate")}</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800">
                {h.tests.map((test) => {
                  const [label, tone] = CHANGE[test.change];
                  return (
                    <tr key={test.test_id}>
                      <td className="py-1 pr-3 font-mono text-zinc-200">
                        {test.test_id} <span className="text-zinc-500">v{test.test_version}</span>
                      </td>
                      <td className="py-1 pr-3">
                        <Badge tone={tone}>{t(label)}</Badge>
                      </td>
                      <td className="py-1 pr-3">
                        <TestStatusBadge status={test.latest} />
                      </td>
                      <td className="py-1 pr-3">{test.previous ? <TestStatusBadge status={test.previous} /> : "—"}</td>
                      <td className="py-1 pr-3 text-zinc-300">
                        {test.failed_runs}/{test.executed_runs}
                      </td>
                      <td className="py-1 text-zinc-300">{rate(test.failure_rate)}</td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
          <ul className="mt-3 flex flex-wrap gap-3 text-xs text-zinc-500">
            {h.runs.map((r) => (
              <li key={r.assessment_id}>
                <a className="font-mono text-emerald-400 hover:underline" href={href("assessments", r.assessment_id)}>
                  {r.assessment_id}
                </a>{" "}
                {r.finished_at ? formatDate(r.finished_at) : ""} ·{" "}
                {t("assessment.history.runFailures", { count: r.summary.failed ?? 0 })}
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </Card>
  );
}
