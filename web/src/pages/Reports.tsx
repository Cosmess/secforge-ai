import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api, call, download } from "../api/client";
import { AssessmentStateBadge } from "../components/labels";
import { Empty, PageTitle } from "../components/Layout";
import { Button } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText } from "../components/ui/field";
import { formatDate } from "../lib/format";
import { href } from "../lib/router";

// Só avaliações concluídas ou parciais têm relatório canônico.
const WITH_REPORT = new Set(["completed", "partial"]);

export function ReportsPage() {
  const assessments = useQuery({
    queryKey: ["assessments", "all"],
    queryFn: () => call(api.GET("/v1/assessments", { params: { query: { limit: 200 } } })),
  });
  const [error, setError] = useState<unknown>(null);
  const rows = (assessments.data ?? []).filter((a) => WITH_REPORT.has(a.state));

  function save(id: string, format: "json" | "md") {
    const base = `/v1/assessments/${encodeURIComponent(id)}`;
    const path = format === "json" ? `${base}/report` : `${base}/report.md`;
    download(path, `${id}.${format}`).catch(setError);
  }

  return (
    <>
      <PageTitle kicker="Relatórios" title="Relatórios de avaliação" />
      <ErrorText error={assessments.error ?? error} />
      <Card>
        <CardHeader
          title="Avaliações com relatório"
          description="JSON é o relatório canônico; Markdown é a renderização dele. Segredos nunca aparecem em nenhum dos dois."
        />
        {assessments.data && rows.length === 0 ? <Empty>Nenhuma avaliação concluída ainda.</Empty> : null}
        <table className="w-full text-left text-sm" data-testid="reports">
          <thead className="text-xs text-zinc-500">
            <tr>
              <th className="py-1 pr-3 font-medium">Avaliação</th>
              <th className="py-1 pr-3 font-medium">Alvo</th>
              <th className="py-1 pr-3 font-medium">Estado</th>
              <th className="py-1 pr-3 font-medium">Concluída</th>
              <th className="py-1 font-medium">Exportar</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-800">
            {rows.map((a) => (
              <tr key={a.id}>
                <td className="py-2 pr-3">
                  <a className="font-mono text-emerald-400 hover:underline" href={href("assessments", a.id)}>
                    {a.id}
                  </a>
                </td>
                <td className="py-2 pr-3">
                  <a className="font-mono text-zinc-300 hover:underline" href={href("targets", a.target_id)}>
                    {a.target_id}
                  </a>
                </td>
                <td className="py-2 pr-3">
                  <AssessmentStateBadge state={a.state} />
                </td>
                <td className="py-2 pr-3 text-xs text-zinc-500">{a.finished_at ? formatDate(a.finished_at) : "—"}</td>
                <td className="flex gap-2 py-2">
                  <Button variant="secondary" onClick={() => save(a.id, "json")}>
                    JSON
                  </Button>
                  <Button variant="secondary" onClick={() => save(a.id, "md")}>
                    Markdown
                  </Button>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  );
}
