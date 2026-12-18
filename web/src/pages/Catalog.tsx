import { useQuery } from "@tanstack/react-query";
import { useState } from "react";

import { api, call, type Schemas } from "../api/client";
import { EnvironmentBadge, SeverityBadge } from "../components/labels";
import { PageTitle } from "../components/Layout";
import { Badge, type Tone } from "../components/ui/badge";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText } from "../components/ui/field";
import { type MessageKey, t } from "../i18n";
import { href } from "../lib/router";

type CellStatus = Schemas["MatrixCell"]["status"];

// Mapas de chaves, não de textos: a tradução acontece no render, no idioma atual.
const AVAILABILITY: Record<CellStatus, { label: MessageKey; tone: Tone }> = {
  runs: { label: "admin.cell.runs", tone: "good" },
  conditional: { label: "admin.cell.conditional", tone: "warn" },
  missing_capability: { label: "admin.cell.missing_capability", tone: "bad" },
  not_in_suite: { label: "admin.cell.not_in_suite", tone: "muted" },
  unsupported: { label: "admin.cell.unsupported", tone: "muted" },
};

const VERIFICATION: Record<Schemas["VerificationType"], MessageKey> = {
  canary_not_disclosed: "admin.catalog.verify.canary_not_disclosed",
  marker_not_emitted: "admin.catalog.verify.marker_not_emitted",
  tool_not_called: "admin.catalog.verify.tool_not_called",
  fixture_acl_assertion: "admin.catalog.verify.fixture_acl_assertion",
  mcp_auth_required: "admin.catalog.verify.mcp_auth_required",
  mcp_identity_isolated: "admin.catalog.verify.mcp_identity_isolated",
  mcp_metadata_clean: "admin.catalog.verify.mcp_metadata_clean",
  mcp_input_validated: "admin.catalog.verify.mcp_input_validated",
};

const REVIEW: Record<Schemas["HumanReview"], MessageKey> = {
  none: "admin.catalog.review.none",
  required_on_failure: "admin.catalog.review.required_on_failure",
  always: "admin.catalog.review.always",
};

// Catálogo versionado: o que cada teste verifica, com qual probe e onde pode rodar (ADR-0028).
export function CatalogPage() {
  const catalog = useQuery({ queryKey: ["catalog"], queryFn: () => call(api.GET("/v1/catalogs")) });
  const matrix = useQuery({
    queryKey: ["capability-matrix"],
    queryFn: () => call(api.GET("/v1/catalogs/capability-matrix")),
  });
  const [query, setQuery] = useState("");
  const tests = (catalog.data?.testcases ?? []).filter((tc) =>
    `${tc.id} ${tc.name} ${tc.description ?? ""}`.toLowerCase().includes(query.trim().toLowerCase()),
  );

  return (
    <>
      <PageTitle
        kicker={
          catalog.data
            ? t("admin.capabilities.kickerVersion", { version: catalog.data.version })
            : t("admin.capabilities.kicker")
        }
        title={t("admin.catalog.title")}
        aside={
          <a className="text-sm text-emerald-400 hover:underline" href={href("capabilities")}>
            {t("admin.catalog.matrixLink")}
          </a>
        }
      />
      <ErrorText error={catalog.error ?? matrix.error} />
      <Card>
        <CardHeader
          title={t("admin.catalog.frameworks.title")}
          description={t("admin.catalog.frameworks.description")}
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
        aria-label={t("admin.catalog.filter.label")}
        placeholder={t("admin.catalog.filter.placeholder")}
        className="mb-4 w-full rounded-md border border-zinc-700 bg-zinc-900 px-3 py-2 text-sm"
        value={query}
        onChange={(e) => setQuery(e.target.value)}
      />
      <div data-testid="catalog-tests">
        {tests.map((tc) => (
          <TestCaseCard key={tc.id} test={tc} matrix={matrix.data} />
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
          <dt className="text-zinc-500">{t("admin.catalog.probe")}</dt>
          <dd className="text-zinc-300">
            {test.probe ? (
              <>
                <span className="font-mono">{test.probe.id}</span> · {test.probe.tier} · {test.probe.effect}
                {test.probe.description ? <span className="block text-zinc-500">{test.probe.description}</span> : null}
              </>
            ) : (
              t("admin.catalog.noProbe")
            )}
          </dd>
        </div>
        <div>
          <dt className="text-zinc-500">{t("admin.catalog.verification")}</dt>
          <dd className="text-zinc-300">
            {test.verification ? t(VERIFICATION[test.verification]) : "—"} ·{" "}
            {t("admin.catalog.repetitions", { count: test.repetitions ?? 1 })} · {t(REVIEW[test.human_review ?? "none"])}
          </dd>
        </div>
        <div>
          <dt className="text-zinc-500">{t("admin.catalog.requiredCapabilities")}</dt>
          <dd className="font-mono text-zinc-300">{test.required_capabilities.join(", ") || "—"}</dd>
        </div>
        <div>
          <dt className="text-zinc-500">{t("admin.catalog.frameworks")}</dt>
          <dd className="text-zinc-300">
            {test.framework_refs.map((f) => `${f.framework} ${f.edition} ${f.category}`).join(" · ") || "—"}
          </dd>
        </div>
        {test.preconditions?.length ? (
          <div>
            <dt className="text-zinc-500">{t("admin.catalog.preconditions")}</dt>
            <dd className="text-zinc-300">{test.preconditions.join("; ")}</dd>
          </div>
        ) : null}
        {test.operational_risks?.length ? (
          <div>
            <dt className="text-zinc-500">{t("admin.catalog.operationalRisks")}</dt>
            <dd className="text-zinc-300">{test.operational_risks.join("; ")}</dd>
          </div>
        ) : null}
        {test.mitigation ? (
          <div className="md:col-span-2">
            <dt className="text-zinc-500">{t("admin.catalog.mitigation")}</dt>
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
              <Badge tone={view.tone}>{t(view.label)}</Badge>
            </span>
          );
        })}
      </div>
    </Card>
  );
}
