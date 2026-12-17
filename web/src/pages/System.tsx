import { useMutation, useQuery } from "@tanstack/react-query";

import { api, call } from "../api/client";
import { PageTitle } from "../components/Layout";
import { Badge } from "../components/ui/badge";
import { Button } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText } from "../components/ui/field";
import { navigate } from "../lib/router";

const LAB_PROJECT = "laboratorio";
const LAB_TARGET = "lab-chat";

/** Cria (se faltar) o projeto e o alvo do laboratório sintético, para o teste de fumaça. */
async function ensureLab(): Promise<void> {
  const projects = await call(api.GET("/v1/projects"));
  if (!projects.some((p) => p.id === LAB_PROJECT)) {
    await call(
      api.POST("/v1/projects", {
        body: { id: LAB_PROJECT, name: "Laboratório local", description: "Chat sintético embutido." },
      }),
    );
  }
  const targets = await call(
    api.GET("/v1/projects/{project_id}/targets", { params: { path: { project_id: LAB_PROJECT } } }),
  );
  if (!targets.some((t) => t.id === LAB_TARGET)) {
    await call(
      api.POST("/v1/targets", {
        body: {
          project_id: LAB_PROJECT,
          id: LAB_TARGET,
          name: "Chat sintético",
          channel: "http",
          environment: "lab",
          base_url: "http://lab.secforge.test/",
          owner: "SecForge AI (laboratório local)",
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
      <PageTitle kicker="Diagnóstico" title="Sistema" />
      <Card>
        <CardHeader
          title="Verificações da instalação"
          description={system.data ? `SecForge AI ${system.data.version} · catálogo ${system.data.catalog_version}` : null}
          actions={
            system.data ? (
              <Badge tone={system.data.healthy ? "good" : "bad"}>
                {system.data.healthy ? "pronto" : "com falhas"}
              </Badge>
            ) : null
          }
        />
        <ErrorText error={system.error} />
        <ul className="divide-y divide-zinc-800 text-sm">
          {system.data?.checks.map((check) => (
            <li key={check.name} className="flex items-center gap-3 py-2">
              <Badge tone={check.ok ? "good" : check.required ? "bad" : "warn"}>
                {check.ok ? "ok" : check.required ? "falha" : "aviso"}
              </Badge>
              <span className="w-44 text-zinc-200">{check.name}</span>
              <span className="text-zinc-400">{check.detail}</span>
            </li>
          ))}
        </ul>
        {system.data ? (
          <p className="mt-3 text-sm text-zinc-400">
            Ambientes habilitados para avaliação:{" "}
            <span className="font-mono text-zinc-200">{system.data.allowed_environments.join(", ")}</span>
            {system.data.allowed_environments.length <= 1
              ? " (alvos reais exigem iniciar o servidor com --allow-environment)"
              : null}
          </p>
        ) : null}
      </Card>
      <Card>
        <CardHeader
          title="Teste de fumaça no laboratório"
          description="Roda o catálogo contra o chat sintético embutido. Nenhum alvo externo é contatado."
        />
        <ErrorText error={lab.error} />
        <Button onClick={() => lab.mutate()} disabled={lab.isPending}>
          Preparar avaliação do laboratório
        </Button>
      </Card>
    </>
  );
}
