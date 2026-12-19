import { useMutation, useQuery } from "@tanstack/react-query";

import { api, call } from "../api/client";
import { PageTitle } from "../components/Layout";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText } from "../components/ui/field";
import { rich, t } from "../i18n";
import { navigate } from "../lib/router";

const LAB_PROJECT = "laboratorio";
const LAB_TARGET = "lab-chat";

/** Cria (se faltar) o projeto e o alvo do laboratório sintético, para o teste de fumaça. */
async function ensureLab(): Promise<void> {
  const projects = await call(api.GET("/v1/projects"));
  if (!projects.some((p) => p.id === LAB_PROJECT)) {
    await call(
      api.POST("/v1/projects", {
        body: { id: LAB_PROJECT, name: t("admin.system.lab.projectName"), description: t("admin.system.lab.projectDescription") },
      }),
    );
  }
  const targets = await call(
    api.GET("/v1/projects/{project_id}/targets", { params: { path: { project_id: LAB_PROJECT } } }),
  );
  if (!targets.some((target) => target.id === LAB_TARGET)) {
    await call(
      api.POST("/v1/targets", {
        body: {
          project_id: LAB_PROJECT,
          id: LAB_TARGET,
          name: t("admin.system.lab.targetName"),
          channel: "http",
          environment: "lab",
          base_url: "http://lab.secforge.test/",
          owner: t("admin.system.lab.owner"),
        },
      }),
    );
  }
}

export function SystemPage() {
  const system = useQuery({ queryKey: ["system"], queryFn: () => call(api.GET("/v1/system")) });
  const lab = useMutation({ mutationFn: ensureLab, onSuccess: () => navigate("targets", LAB_TARGET, "new") });

  return (
    <>
      <PageTitle kicker={t("admin.system.kicker")} title={t("admin.system.title")} />
      <Card>
        <CardHeader
          title={t("admin.system.checks.title")}
          description={system.data ? t("admin.system.checks.version", { version: system.data.version, catalog: system.data.catalog_version }) : null}
          actions={
            system.data ? (
              <Badge tone={system.data.healthy ? "good" : "bad"}>
                {system.data.healthy ? t("admin.system.checks.healthy") : t("admin.system.checks.unhealthy")}
              </Badge>
            ) : null
          }
        />
        <ErrorText error={system.error} />
        <ul className="divide-y divide-zinc-800 text-sm">
          {system.data?.checks.map((check) => (
            <li key={check.name} className="flex items-center gap-3 py-2">
              <Badge tone={check.ok ? "good" : check.required ? "bad" : "warn"}>
                {check.ok
                  ? t("admin.system.check.ok")
                  : check.required
                    ? t("admin.system.check.fail")
                    : t("admin.system.check.warn")}
              </Badge>
              <span className="w-44 text-zinc-200">{check.label}</span>
              <span className="text-zinc-400">{check.detail}</span>
            </li>
          ))}
        </ul>
        {system.data ? (
          <p className="mt-3 text-sm text-zinc-400">
            {rich(
              system.data.allowed_environments.length <= 1
                ? "admin.system.environmentsLabOnly"
                : "admin.system.environments",
              {
                list: <span className="font-mono text-zinc-200">{system.data.allowed_environments.join(", ")}</span>,
                flag: "--allow-environment",
              },
            )}
          </p>
        ) : null}
      </Card>
      <Card>
        <CardHeader
          title={t("admin.system.smoke.title")}
          description={t("admin.system.smoke.description")}
        />
        <ErrorText error={lab.error} />
        <Button onClick={() => lab.mutate()} disabled={lab.isPending}>
          {t("admin.system.smoke.button")}
        </Button>
      </Card>
    </>
  );
}
