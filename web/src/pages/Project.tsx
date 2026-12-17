import { useQuery } from "@tanstack/react-query";

import { api, call } from "../api/client";
import { EnvironmentBadge } from "../components/labels";
import { Empty, PageTitle } from "../components/Layout";
import { NewTargetForm } from "../components/NewTargetForm";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText } from "../components/ui/field";
import { href } from "../lib/router";

export function ProjectPage({ id }: { id: string }) {
  const targets = useQuery({
    queryKey: ["targets", id],
    queryFn: () => call(api.GET("/v1/projects/{project_id}/targets", { params: { path: { project_id: id } } })),
  });

  return (
    <>
      <PageTitle kicker={<a href={href()}>Início</a>} title={`Projeto ${id}`} />
      <Card>
        <CardHeader
          title="Alvos"
          description="Cada alvo mostra o ambiente. Fora do laboratório, nada é executado sem autorização válida."
        />
        <ErrorText error={targets.error} />
        {targets.data?.length === 0 ? <Empty>Nenhum alvo neste projeto.</Empty> : null}
        <ul className="divide-y divide-zinc-800 text-sm">
          {targets.data?.map((t) => (
            <li key={t.id} className="flex flex-wrap items-center gap-3 py-2">
              <a className="text-emerald-400 hover:underline" href={href("targets", t.id)}>
                {t.name}
              </a>
              <EnvironmentBadge environment={t.environment} />
              <span className="font-mono text-xs text-zinc-500">{t.channel}</span>
              <span className="truncate font-mono text-xs text-zinc-500">{t.base_url}</span>
            </li>
          ))}
        </ul>
      </Card>
      <NewTargetForm projectId={id} />
    </>
  );
}
