import { useQuery } from "@tanstack/react-query";

import { api, call } from "../api/client";
import type { components } from "../api/schema";
import { PageTitle } from "../components/Layout";
import { Badge, type Tone } from "../components/ui/badge";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText } from "../components/ui/field";

type CellStatus = components["schemas"]["MatrixCell"]["status"];
type Level = "verified" | "conditional" | "none";

const CELL: Record<CellStatus, { label: string; tone: Tone }> = {
  runs: { label: "roda", tone: "good" },
  conditional: { label: "condicional", tone: "warn" },
  missing_capability: { label: "falta capacidade", tone: "bad" },
  not_in_suite: { label: "—", tone: "muted" },
  unsupported: { label: "não suportado", tone: "muted" },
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
        kicker={data ? `Catálogo v${data.catalog_version}` : "Catálogo"}
        title="Capacidades por canal"
      />
      <ErrorText error={matrix.error} />
      <Card>
        <CardHeader
          title="Rotas de acesso"
          description="Cada canal no laboratório ou num alvo real: capacidades sempre presentes e as que dependem do perfil."
        />
        <ul className="divide-y divide-zinc-800 text-sm" data-testid="routes">
          {routes.map((r) => (
            <li key={r.id} className="py-2">
              <div className="flex flex-wrap items-center gap-2">
                <span className="font-mono text-zinc-100">{r.id}</span>
                <Badge tone={r.access === "lab" ? "info" : "neutral"}>
                  {r.access === "lab" ? "laboratório" : "alvo real"}
                </Badge>
                {r.supported_by_platform ? null : <Badge tone="muted">não suportado</Badge>}
                <span className="text-zinc-400">{r.title}</span>
              </div>
              <p className="mt-1 text-xs text-zinc-500">
                Capacidades: {r.capabilities.length ? r.capabilities.join(", ") : "—"}
                {r.conditional_capabilities.map((c) => (
                  <span key={c.capability}>
                    {" · "}
                    {c.capability} se {c.condition}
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
          title="Testes por rota"
          description="Condicional: roda se a condição do perfil for atendida; senão, o resultado é NOT_TESTED."
        />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs" data-testid="matrix">
            <thead className="text-zinc-500">
              <tr>
                <th className="py-1 pr-3 font-medium">Teste</th>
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
                        <Badge tone={view.tone}>{view.label}</Badge>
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
          title="Cobertura por categoria"
          description="✔ algum teste roda; ◐ só com condição; — nenhum teste. Rodar não significa cobrir a categoria inteira."
        />
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="text-zinc-500">
              <tr>
                <th className="py-1 pr-3 font-medium">Categoria</th>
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
