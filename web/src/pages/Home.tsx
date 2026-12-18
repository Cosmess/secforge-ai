import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api, call } from "../api/client";
import { AssessmentStateBadge } from "../components/labels";
import { Empty, PageTitle } from "../components/Layout";
import { Button } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Input } from "../components/ui/field";
import { t } from "../i18n";
import { formatDate } from "../lib/format";
import { href } from "../lib/router";

export function HomePage() {
  const assessments = useQuery({
    queryKey: ["assessments"],
    queryFn: () => call(api.GET("/v1/assessments", { params: { query: { limit: 10 } } })),
    refetchInterval: 5000,
  });
  const triage = useQuery({
    queryKey: ["findings", "candidate"],
    queryFn: () => call(api.GET("/v1/findings", { params: { query: { state: "candidate", limit: 1 } } })),
  });
  const active = assessments.data?.filter((a) => ["queued", "running", "cancelling"].includes(a.state));

  return (
    <>
      <PageTitle kicker={t("target.home.kicker")} title={t("common.nav.home")} />
      <div className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardHeader title={t("target.home.running")} />
          <p className="font-mono text-2xl text-zinc-50">{active?.length ?? "—"}</p>
        </Card>
        <Card>
          <CardHeader title={t("target.home.triage")} description={t("target.home.triageHint")} />
          <p className="font-mono text-2xl text-zinc-50">{triage.data?.total ?? "—"}</p>
        </Card>
        <Card>
          <CardHeader title={t("target.home.firstTime")} />
          <a className="text-sm text-emerald-400 hover:underline" href={href("system")}>
            {t("target.home.checkInstall")}
          </a>
        </Card>
      </div>
      <Card>
        <CardHeader title={t("target.home.recent")} />
        <ErrorText error={assessments.error} />
        {assessments.data?.length === 0 ? <Empty>{t("target.home.noAssessments")}</Empty> : null}
        <ul className="divide-y divide-zinc-800 text-sm">
          {assessments.data?.map((a) => (
            <li key={a.id} className="flex items-center gap-3 py-2">
              <a className="font-mono text-emerald-400 hover:underline" href={href("assessments", a.id)}>
                {a.id}
              </a>
              <AssessmentStateBadge state={a.state} />
              <span className="text-zinc-400">{t("target.home.targetRef", { id: a.target_id })}</span>
              <span className="ml-auto text-xs text-zinc-500">{formatDate(a.created_at)}</span>
            </li>
          ))}
        </ul>
      </Card>
      <Projects />
    </>
  );
}

function Projects() {
  const queryClient = useQueryClient();
  const projects = useQuery({ queryKey: ["projects"], queryFn: () => call(api.GET("/v1/projects")) });
  const [id, setId] = useState("");
  const [name, setName] = useState("");
  const create = useMutation({
    mutationFn: () => call(api.POST("/v1/projects", { body: { id, name } })),
    onSuccess: async () => {
      setId("");
      setName("");
      await queryClient.invalidateQueries({ queryKey: ["projects"] });
    },
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate();
  }

  return (
    <Card>
      <CardHeader title={t("target.projects.title")} />
      <ul className="mb-4 divide-y divide-zinc-800 text-sm">
        {projects.data?.map((p) => (
          <li key={p.id} className="py-2">
            <a className="text-emerald-400 hover:underline" href={href("projects", p.id)}>
              {p.name}
            </a>{" "}
            <span className="font-mono text-xs text-zinc-500">{p.id}</span>
          </li>
        ))}
      </ul>
      {projects.data?.length === 0 ? <Empty>{t("target.projects.empty")}</Empty> : null}
      <form onSubmit={submit} className="mt-3 grid gap-3 md:grid-cols-[1fr_2fr_auto] md:items-end">
        <Field label={t("target.projects.idLabel")} hint={t("target.projects.idHint")}>
          {(fid) => <Input id={fid} required value={id} onChange={(e) => setId(e.target.value)} />}
        </Field>
        <Field label={t("target.projects.name")}>
          {(fid) => <Input id={fid} required value={name} onChange={(e) => setName(e.target.value)} />}
        </Field>
        <Button type="submit" disabled={create.isPending}>
          {t("target.projects.create")}
        </Button>
      </form>
      <div className="mt-2">
        <ErrorText error={create.error} />
      </div>
    </Card>
  );
}
