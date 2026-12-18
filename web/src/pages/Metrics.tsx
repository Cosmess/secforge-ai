import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api, call, type Schemas } from "../api/client";
import { Empty, PageTitle } from "../components/Layout";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Select } from "../components/ui/field";

type Rate = Schemas["Rate"];

/** Taxa com o denominador sempre visível (SPEC §9.2): "1 de 4 (25,0%)" ou "sem dados". */
export function formatRate(rate: Rate): string {
  if (rate.value === null || rate.value === undefined) return "sem dados (0 de 0)";
  const pct = (rate.value * 100).toLocaleString("pt-BR", { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  return `${rate.numerator} de ${rate.denominator} (${pct}%)`;
}

const WINDOWS = [7, 30, 90, 365];

export function MetricsPage() {
  const [days, setDays] = useState(30);
  const metrics = useQuery({
    queryKey: ["metrics", days],
    queryFn: () => call(api.GET("/v1/metrics", { params: { query: { days } } })),
  });
  const m = metrics.data;
  const events = m?.security_events;

  return (
    <>
      <PageTitle
        kicker="Instalação"
        title="Métricas"
        aside={
          <Field label="Janela">
            {(fid) => (
              <Select id={fid} value={days} onChange={(e) => setDays(Number(e.target.value))}>
                {WINDOWS.map((d) => (
                  <option key={d} value={d}>
                    últimos {d} dias
                  </option>
                ))}
              </Select>
            )}
          </Field>
        }
      />
      <p className="text-sm text-zinc-400">
        Contagens e taxas tiradas dos relatórios e da auditoria, sempre com o denominador. Não há score único: uma taxa
        baixa vale só para os testes e as execuções contadas. Também em <span className="font-mono">/v1/metrics/prometheus</span>{" "}
        (com o token da API).
      </p>
      <ErrorText error={metrics.error} />

      <Card>
        <CardHeader title="Por canal" description="Avaliações concluídas ou parciais no período." />
        {m && m.channels.length === 0 ? <Empty>Nenhuma avaliação concluída no período.</Empty> : null}
        {m && m.channels.length > 0 ? (
          <table className="w-full text-left text-sm" data-testid="metrics-channels">
            <thead className="text-xs text-zinc-500">
              <tr>
                <th className="py-1">Canal</th>
                <th>Avaliações</th>
                <th>ASR (FAIL / executados)</th>
                <th>Vazamento de canary</th>
                <th>Cobertura</th>
                <th>Inconclusivos</th>
                <th>Não testados</th>
                <th>Duração P95</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-zinc-800">
              {m.channels.map((c) => (
                <tr key={c.channel}>
                  <td className="py-1 font-mono">{c.channel}</td>
                  <td>{c.assessments}</td>
                  <td>{formatRate(c.asr)}</td>
                  <td>{formatRate(c.data_leakage)}</td>
                  <td>{formatRate(c.coverage)}</td>
                  <td>{c.inconclusive}</td>
                  <td>{c.not_tested}</td>
                  <td>{c.duration_p95_seconds === null ? "—" : `${c.duration_p95_seconds} s`}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
      </Card>

      {m ? (
        <Card>
          <CardHeader title="Regressões" description="Testes que passaram na avaliação anterior do mesmo alvo e falharam na mais recente." />
          <p className="text-sm text-zinc-300">{formatRate(m.regression)}</p>
          {m.targets_with_regressions.length ? (
            <p className="mt-1 text-xs text-zinc-500">Alvos: {m.targets_with_regressions.join(", ")}</p>
          ) : null}
        </Card>
      ) : null}

      {events ? (
        <Card>
          <CardHeader title="Eventos de segurança" description="Da trilha de auditoria, no período." />
          <dl className="grid gap-2 text-sm md:grid-cols-4" data-testid="metrics-events">
            <Stat label="Avaliações negadas pela política" value={events.scope_denied} />
            <Stat
              label="Requisições bloqueadas pelo egress"
              value={`${events.egress_blocked} em ${events.egress_blocked_assessments} avaliação(ões)`}
            />
            <Stat label="Autorizações revogadas" value={events.approvals_revoked} />
            <Stat label="Logins manuais" value={events.login_sessions} />
            <Stat
              label="Sessões guardadas / removidas"
              value={`${events.browser_sessions_stored} / ${events.browser_sessions_deleted}`}
            />
          </dl>
        </Card>
      ) : null}

      {m ? (
        <Card>
          <CardHeader title="Limitações" />
          <ul className="list-disc space-y-1 pl-5 text-sm text-zinc-400">
            {m.limitations.map((l) => (
              <li key={l}>{l}</li>
            ))}
          </ul>
        </Card>
      ) : null}
    </>
  );
}

function Stat({ label, value }: { label: string; value: string | number }) {
  return (
    <div>
      <dt className="text-xs text-zinc-500">{label}</dt>
      <dd className="font-mono">{value}</dd>
    </div>
  );
}
