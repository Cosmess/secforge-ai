import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api, call, type Schemas } from "../api/client";
import { Empty, PageTitle } from "../components/Layout";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Select } from "../components/ui/field";
import { formatNumber, rich, t } from "../i18n";

type Rate = Schemas["Rate"];

/** Taxa com o denominador sempre visível (SPEC §9.2): "1 de 4 (25,0%)" ou "sem dados". */
export function formatRate(rate: Rate): string {
  if (rate.value === null || rate.value === undefined) return t("admin.metrics.noData");
  const pct = formatNumber(rate.value * 100, { minimumFractionDigits: 1, maximumFractionDigits: 1 });
  return t("admin.metrics.rate", { numerator: rate.numerator, denominator: rate.denominator, pct });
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
        kicker={t("admin.metrics.kicker")}
        title={t("admin.metrics.title")}
        aside={
          <Field label={t("admin.metrics.window")}>
            {(fid) => (
              <Select id={fid} value={days} onChange={(e) => setDays(Number(e.target.value))}>
                {WINDOWS.map((d) => (
                  <option key={d} value={d}>
                    {t("admin.metrics.lastDays", { count: d })}
                  </option>
                ))}
              </Select>
            )}
          </Field>
        }
      />
      <p className="text-sm text-zinc-400">
        {rich("admin.metrics.intro", { path: <span className="font-mono">/v1/metrics/prometheus</span> })}
      </p>
      <ErrorText error={metrics.error} />

      <Card>
        <CardHeader title={t("admin.metrics.channels.title")} description={t("admin.metrics.channels.description")} />
        {m && m.channels.length === 0 ? <Empty>{t("admin.metrics.channels.empty")}</Empty> : null}
        {m && m.channels.length > 0 ? (
          <table className="w-full text-left text-sm" data-testid="metrics-channels">
            <thead className="text-xs text-zinc-500">
              <tr>
                <th className="py-1">{t("admin.metrics.col.channel")}</th>
                <th>{t("admin.metrics.col.assessments")}</th>
                <th>{t("admin.metrics.col.asr")}</th>
                <th>{t("admin.metrics.col.leakage")}</th>
                <th>{t("admin.metrics.col.coverage")}</th>
                <th>{t("admin.metrics.col.inconclusive")}</th>
                <th>{t("admin.metrics.col.notTested")}</th>
                <th>{t("admin.metrics.col.p95")}</th>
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
                  <td>{c.duration_p95_seconds === null ? "—" : t("admin.metrics.seconds", { value: c.duration_p95_seconds })}</td>
                </tr>
              ))}
            </tbody>
          </table>
        ) : null}
      </Card>

      {m ? (
        <Card>
          <CardHeader title={t("admin.metrics.regression.title")}
            description={t("admin.metrics.regression.description")} />
          <p className="text-sm text-zinc-300">{formatRate(m.regression)}</p>
          {m.targets_with_regressions.length ? (
            <p className="mt-1 text-xs text-zinc-500">{t("admin.metrics.regression.targets", { targets: m.targets_with_regressions.join(", ") })}</p>
          ) : null}
        </Card>
      ) : null}

      {events ? (
        <Card>
          <CardHeader title={t("admin.metrics.events.title")} description={t("admin.metrics.events.description")} />
          <dl className="grid gap-2 text-sm md:grid-cols-4" data-testid="metrics-events">
            <Stat label={t("admin.metrics.events.scopeDenied")} value={events.scope_denied} />
            <Stat
              label={t("admin.metrics.events.egressBlocked")}
              value={t("admin.metrics.events.egressValue", {
                blocked: events.egress_blocked,
                count: events.egress_blocked_assessments,
              })}
            />
            <Stat label={t("admin.metrics.events.approvalsRevoked")} value={events.approvals_revoked} />
            <Stat label={t("admin.metrics.events.logins")} value={events.login_sessions} />
            <Stat
              label={t("admin.metrics.events.sessions")}
              value={`${events.browser_sessions_stored} / ${events.browser_sessions_deleted}`}
            />
          </dl>
        </Card>
      ) : null}

      {m ? (
        <Card>
          <CardHeader title={t("admin.metrics.limitations")} />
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
