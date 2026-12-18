import { useQuery } from "@tanstack/react-query";

import { api, call } from "../api/client";
import { PageTitle } from "../components/Layout";
import { Badge } from "../components/ui/badge";
import { Card } from "../components/ui/card";
import { ErrorText } from "../components/ui/field";
import { t } from "../i18n";
import { formatDate } from "../lib/format";

export function AuditPage() {
  const audit = useQuery({
    queryKey: ["audit"],
    queryFn: () => call(api.GET("/v1/audit", { params: { query: { limit: 200 } } })),
  });
  return (
    <>
      <PageTitle kicker={t("admin.audit.kicker")} title={t("admin.audit.title")} />
      <Card>
        <ErrorText error={audit.error} />
        <table className="w-full text-left text-sm">
          <thead className="text-xs text-zinc-500">
            <tr>
              <th className="py-1 pr-3 font-medium">{t("admin.audit.col.when")}</th>
              <th className="py-1 pr-3 font-medium">{t("admin.audit.col.event")}</th>
              <th className="py-1 pr-3 font-medium">{t("admin.audit.col.actor")}</th>
              <th className="py-1 pr-3 font-medium">{t("admin.audit.col.subject")}</th>
              <th className="py-1 font-medium">{t("admin.audit.col.data")}</th>
            </tr>
          </thead>
          <tbody className="divide-y divide-zinc-800">
            {audit.data?.map((e) => (
              <tr key={e.id}>
                <td className="py-1 pr-3 text-xs whitespace-nowrap text-zinc-500">{formatDate(e.at)}</td>
                <td className="py-1 pr-3">
                  <Badge tone={e.type.includes("denied") || e.type.includes("violation") ? "bad" : "neutral"}>{e.type}</Badge>
                </td>
                <td className="py-1 pr-3 text-zinc-300">{e.actor}</td>
                <td className="py-1 pr-3 font-mono text-xs">{e.subject_id ?? "—"}</td>
                <td className="py-1 font-mono text-[11px] break-all text-zinc-500">{JSON.stringify(e.data)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </Card>
    </>
  );
}
