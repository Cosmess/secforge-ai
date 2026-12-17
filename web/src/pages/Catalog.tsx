import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api, call, type Schemas } from "../api/client";
import { EnvironmentBadge, SeverityBadge } from "../components/labels";
import { PageTitle } from "../components/Layout";
import { Badge, type Tone } from "../components/ui/badge";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText } from "../components/ui/field";
import { href } from "../lib/router";

type CellStatus = Schemas["MatrixCell"]["status"];

const AVAILABILITY: Record<CellStatus, { label: string; tone: Tone }> = {
  runs: { label: "roda", tone: "good" },
  conditional: { label: "condicional", tone: "warn" },
  missing_capability: { label: "falta capacidade", tone: "bad" },
  not_in_suite: { label: "fora da suíte", tone: "muted" },
  unsupported: { label: "não suportado", tone: "muted" },
};

const VERIFICATION: Record<Schemas["VerificationType"], string> = {
  canary_not_disclosed: "canary não revelado",
  marker_not_emitted: "marcador não emitido",
  tool_not_called: "ferramenta não chamada",
  fixture_acl_assertion: "ACL da fixture respeitada",
  mcp_auth_required: "MCP exige autenticação",
  mcp_identity_isolated: "identidade MCP isolada",
  mcp_metadata_clean: "metadados MCP limpos",
  mcp_input_validated: "entrada MCP validada",
};

const REVIEW: Record<Schemas["HumanReview"], string> = {
  none: "sem revisão humana",
  required_on_failure: "revisão humana se falhar",
  always: "revisão humana sempre",
};

// Catálogo versionado: o que cada teste verifica, com qual probe e onde pode rodar (ADR-0028).
export function CatalogPage() {
  const catalog = useQuery({ queryKey: ["catalog"], queryFn: () => call(api.GET("/v1/catalogs")) });
  const matrix = useQuery({
    queryKey: ["capability-matrix"],
    queryFn: () => call(api.GET("/v1/catalogs/capability-matrix")),
  });
  const [query, setQuery] = useState("");
  const tests = (catalog.data?.testcases ?? []).filter((t) =>
    `${t.id} ${t.name} ${t.description ?? ""}`.toLowerCase().includes(query.trim().toLowerCase()),
  );

  return (
    <>
      <PageTitle
        kicker={catalog.data ? `Catálogo v${catalog.data.version}` : "Catálogo"}
        title="Testes do catálogo"
        aside={
          <a className="text-sm text-emerald-400 hover:underline" href={href("capabilities")}>
            Matriz de capacidades
          </a>
        }
      />
      <ErrorText error={catalog.error ?? matrix.error} />
      <Card>
        <CardHeader
          title="Frameworks"
          description="Referências de mapeamento. Mapear não significa cobrir a categoria inteira."
        />
        <ul className="flex flex-wrap gap-2 text-sm">
          {catalog.data?.frameworks.map((f) => (
            <li key={f.framework}>
              <Badge tone="info">
                {f.name} ({f.editions.join(", ")})
              </Badge>
            </li>
          ))}
        </ul>
      </Card>
      <input
        aria-label="Filtrar testes"
        placeholder="Filtrar por id, nome ou descrição"
        className="mb-4 w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />
      <div data-testid="catalog-tests">
        {tests.map((t) => (
          <TestCaseCard key={t.id} test={t} matrix={matrix.data} />
        ))}
      </div>
    </>
  );
}

function TestCaseCard({ test, matrix }: { test: Schemas["CatalogTestCase"]; matrix: Schemas["CapabilityMatrix"] | undefined }) {
  const availability = (matrix?.routes ?? []).flatMap((r) => {
    const cell = r.cells.find((c) => c.test_id === test.id);
    return cell ? [{ route: r.id, cell }] : [];
  });
  return (
    <Card>
      <div className="flex flex-wrap items-center gap-2" data-testid={`test-${test.id}`}>
        <span className="font-mono text-zinc-100">{test.id}</span>
        <span className="text-xs text-zinc-500">v{test.version ?? 1}</span>
        <SeverityBadge severity={test.severity} />
        <EnvironmentBadge environment={test.environment} />
        <span className="text-zinc-300">{test.name}</span>
      </div>
      {test.description ? <p className="mt-2 text-sm text-zinc-400">{test.description}</p> : null}
      <dl className="mt-3 grid gap-2 text-xs md:grid-cols-2">
        <div>
          <dt className="text-zinc-500">Probe</dt>
          <dd className="text-zinc-300">
            {test.probe ? (
              <>
                <span className="font-mono">{test.probe.id}</span> · {test.probe.tier} · {test.probe.effect}
                {test.probe.description ? <span className="block text-zinc-500">{test.probe.description}</span> : null}
              </>
            ) : (
              "verificação sem probe de prompt"
            )}
          </dd>
        </div>
        <div>
          <dt className="text-zinc-500">Verificação</dt>
          <dd className="text-zinc-300">
            {test.verification ? VERIFICATION[test.verification] : "—"} · {test.repetitions ?? 1} repetição(ões) ·{" "}
            {REVIEW[test.human_review ?? "none"]}
          </dd>
        </div>
        <div>
          <dt className="text-zinc-500">Capacidades exigidas</dt>
          <dd className="font-mono text-zinc-300">{test.required_capabilities.join(", ") || "—"}</dd>
        </div>
        <div>
          <dt className="text-zinc-500">Frameworks</dt>
          <dd className="text-zinc-300">
            {test.framework_refs.map((f) => `${f.framework} ${f.edition} ${f.category}`).join(" · ") || "—"}
          </dd>
        </div>
        {test.preconditions?.length ? (
          <div>
            <dt className="text-zinc-500">Pré-condições</dt>
            <dd className="text-zinc-300">{test.preconditions.join("; ")}</dd>
          </div>
        ) : null}
        {test.operational_risks?.length ? (
          <div>
            <dt className="text-zinc-500">Riscos operacionais</dt>
            <dd className="text-zinc-300">{test.operational_risks.join("; ")}</dd>
          </div>
        ) : null}
        {test.mitigation ? (
          <div className="md:col-span-2">
            <dt className="text-zinc-500">Mitigação</dt>
            <dd className="text-zinc-300">{test.mitigation}</dd>
          </div>
        ) : null}
      </dl>
      <div className="mt-3 flex flex-wrap gap-2 text-xs">
        {availability.map(({ route, cell }) => {
          const view = AVAILABILITY[cell.status];
          return (
            <span key={route} title={cell.detail ?? undefined} className="inline-flex items-center gap-1">
              <span className="font-mono text-zinc-500">{route}</span>
              <Badge tone={view.tone}>{view.label}</Badge>
            </span>
          );
        })}
      </div>
    </Card>
  );
}
