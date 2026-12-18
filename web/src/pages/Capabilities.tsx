import { useQuery } from "@tanstack/react-query";

import { api, call } from "../api/client";
import type { components } from "../api/schema";
import { PageTitle } from "../components/Layout";
import { Badge, type Tone } from "../components/ui/badge";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText } from "../components/ui/field";
import { type MessageKey, t } from "../i18n";

type CellStatus = components["schemas"]["MatrixCell"]["status"];
type Level = "verified" | "conditional" | "none";

// Chaves, não textos: o rótulo é traduzido no render. `null` mostra só o travessão.
const CELL: Record<CellStatus, { label: MessageKey | null; tone: Tone }> = {
  runs: { label: "admin.cell.runs", tone: "good" },
  conditional: { label: "admin.cell.conditional", tone: "warn" },
  missing_capability: { label: "admin.cell.missing_capability", tone: "bad" },
  not_in_suite: { label: null, tone: "muted" },
  unsupported: { label: "admin.cell.unsupported", tone: "muted" },
};
const LEVEL: Record<Level, string> = { verified: "✔", conditional: "◐", none: "—" };

// Matriz de capacidades (ADR-0028): o que cada canal oferece e quais testes do catálogo executa.
export function CapabilitiesPage() {
  const matrix = useQuery({
    queryKey: ["capability-matrix"],
    queryFn: () => call(api.GET("/v1/catalogs/capability-matrix")),
  });
  const data = matrix.data;
  const routes = data?.routes ?? [];
  const testIds = routes[0]?.cells.map((c) => c.test_id) ?? [];

  return (
    <>
      <PageTitle
        kicker={data ? t("admin.capabilities.kickerVersion", { version: data.catalog_version }) : t("admin.capabilities.kicker")}
        title={t("admin.capabilities.title")}
      />
      <ErrorText error={matrix.error} />
      <Card>
        <CardHeader
          title={t("admin.capabilities.routes.title")}
          description={t("admin.capabilities.routes.description")}
        />
        <ul className="divide-y divide-zinc-800 text-sm" data-testid="routes">
          {routes.map((r) => (
            <li key={r.id} className="py-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-zinc-100">{r.id}</span>
                <Badge tone={r.access === "lab" ? "info" : "neutral"}>
                  {r.access === "lab" ? t("admin.capabilities.access.lab") : t("admin.capabilities.access.real")}
                </Badge>
                {r.supported_by_platform ? null : <Badge tone="muted">{t("admin.cell.unsupported")}</Badge>}
                <span className="text-zinc-400">{r.title}</span>
              </div>
              <p className="mt-1 text-xs text-zinc-500">
                {t("admin.capabilities.list", { list: r.capabilities.length ? r.capabilities.join(", ") : "—" })}
                {r.conditional_capabilities.map((c) => (
                  <span key={c.capability}>
                    {" · "}
                    {t("admin.capabilities.conditional", { capability: c.capability, condition: c.condition })}
                  </span>
                ))}
              </p>
              {r.note ? <p className="text-xs text-zinc-500">{r.note}</p> : null}
            </li>
          ))}
        </ul>
      </Card>
      <Card>
        <CardHeader
          title={t("admin.capabilities.matrix.title")}
          description={t("admin.capabilities.matrix.description")}
        />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs" data-testid="matrix">
            <thead className="text-zinc-500">
              <tr>
                <th className="py-1 pr-3 font-medium">{t("admin.capabilities.col.test")}</th>
                {routes.map((r) => (
                  <th key={r.id} className="py-1 pr-3 font-mono font-medium">
                    {r.id}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {testIds.map((id, i) => (
                <tr key={id} className="border-t border-zinc-800">
                  <td className="py-1 pr-3 font-mono text-zinc-200">{id}</td>
                  {routes.map((r) => {
                    const cell = r.cells[i];
                    if (!cell) return <td key={r.id} />;
                    const view = CELL[cell.status];
                    return (
                      <td key={r.id} className="py-1 pr-3" title={cell.detail ?? undefined}>
                        <Badge tone={view.tone}>{view.label ? t(view.label) : "—"}</Badge>
                      </td>
                    );
                  })}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
      <Card>
        <CardHeader
          title={t("admin.capabilities.coverage.title")}
          description={t("admin.capabilities.coverage.description")}
        />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-zinc-500">
              <tr>
                <th className="py-1 pr-3 font-medium">{t("admin.capabilities.col.category")}</th>
                {routes.map((r) => (
                  <th key={r.id} className="py-1 pr-3 font-mono font-medium">
                    {r.id}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {(data?.categories ?? []).map((c) => (
                <tr key={`${c.edition}-${c.category}`} className="border-t border-zinc-800">
                  <td className="py-1 pr-3 text-zinc-200">
                    {c.framework} {c.edition} {c.category} {c.name}
                  </td>
                  {routes.map((r) => (
                    <td key={r.id} className="py-1 pr-3 text-zinc-300">
                      {LEVEL[c.levels[r.id] ?? "none"]}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </>
  );
}
