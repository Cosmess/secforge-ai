import { useQuery } from "@tanstack/react-query";

import { api, call } from "../api/client";
import { EnvironmentBadge } from "../components/labels";
import { Empty, PageTitle } from "../components/Layout";
import { NewTargetForm } from "../components/NewTargetForm";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText } from "../components/ui/field";
import { t } from "../i18n";
import { href } from "../lib/router";

export function ProjectPage({ id }: { id: string }) {
  const targets = useQuery({
    queryKey: ["targets", id],
    queryFn: () => call(api.GET("/v1/projects/{project_id}/targets", { params: { path: { project_id: id } } })),
  });

  return (
    <>
      <PageTitle kicker={<a href={href()}>{t("common.nav.home")}</a>} title={t("target.project.title", { id })} />
      <Card>
        <CardHeader
          title={t("target.project.targets")}
          description={t("target.project.targetsHint")}
        />
        <ErrorText error={targets.error} />
        {targets.data?.length === 0 ? <Empty>{t("target.project.empty")}</Empty> : null}
        <ul className="divide-y divide-zinc-800 text-sm">
          {targets.data?.map((tg) => (
            <li key={tg.id} className="flex flex-wrap items-center gap-3 py-2">
              <a className="text-emerald-400 hover:underline" href={href("targets", tg.id)}>
                {tg.name}
              </a>
              <EnvironmentBadge environment={tg.environment} />
              <span className="font-mono text-xs text-zinc-500">{tg.channel}</span>
              <span className="truncate font-mono text-xs text-zinc-500">{tg.base_url}</span>
            </li>
          ))}
        </ul>
      </Card>
      <NewTargetForm projectId={id} />
    </>
  );
}
