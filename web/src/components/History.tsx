import { useQuery } from "@tanstack/react-query";

import { api, call, type Schemas } from "../api/client";
import { formatDate } from "../lib/format";
import { href } from "../lib/router";
import { Empty } from "./Layout";
import { TestStatusBadge } from "./labels";
import { Badge, type Tone } from "./ui/badge";
import { Card, CardHeader } from "./ui/card";
import { ErrorText } from "./ui/field";

const CHANGE: Record<Schemas["TestTrend"]["change"], [string, Tone]> = {
  regression: ["regressão", "bad"],
  fixed: ["corrigido", "good"],
  unchanged: ["sem mudança", "muted"],
  new: ["novo", "info"],
  not_comparable: ["não comparável", "muted"],
};

function rate(value: number | null | undefined): string {
  return value == null ? "—" : `${Math.round(value * 100)}%`;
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
        title="Tendência e regressões"
        description="Compara a avaliação concluída mais recente com a anterior. Taxa de falha conta só execuções com PASS ou FAIL."
      />
      <ErrorText error={history.error} />
      {h && h.runs.length === 0 ? <Empty>Sem avaliações concluídas para comparar.</Empty> : null}
      {h && h.runs.length > 0 ? (
        <>
          <p className="mb-3 text-sm text-zinc-300" data-testid="history-summary">
            {h.runs.length} avaliação(ões) comparada(s) · {h.regressions.length} regressão(ões) · {h.fixed.length}{" "}
            corrigido(s)
          </p>
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs" data-testid="history">
              <thead className="text-zinc-500">
                <tr>
                  <th className="py-1 pr-3 font-medium">Teste</th>
                  <th className="py-1 pr-3 font-medium">Mudança</th>
                  <th className="py-1 pr-3 font-medium">Atual</th>
                  <th className="py-1 pr-3 font-medium">Anterior</th>
                  <th className="py-1 pr-3 font-medium">Execuções com falha</th>
                  <th className="py-1 font-medium">Taxa de falha</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-zinc-800">
                {h.tests.map((t) => {
                  const [label, tone] = CHANGE[t.change];
                  return (
                    <tr key={t.test_id}>
                      <td className="py-1 pr-3 font-mono text-zinc-200">
                        {t.test_id} <span className="text-zinc-500">v{t.test_version}</span>
                      </td>
                      <td className="py-1 pr-3">
                        <Badge tone={tone}>{label}</Badge>
                      </td>
                      <td className="py-1 pr-3">
                        <TestStatusBadge status={t.latest} />
                      </td>
                      <td className="py-1 pr-3">{t.previous ? <TestStatusBadge status={t.previous} /> : "—"}</td>
                      <td className="py-1 pr-3 text-zinc-300">
                        {t.failed_runs}/{t.executed_runs}
                      </td>
                      <td className="py-1 text-zinc-300">{rate(t.failure_rate)}</td>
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
                {r.finished_at ? formatDate(r.finished_at) : ""} · {r.summary.failed} falha(s)
              </li>
            ))}
          </ul>
        </>
      ) : null}
    </Card>
  );
}
