import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api, call } from "../api/client";
import { AssessmentStateBadge } from "../components/labels";
import { Empty, PageTitle } from "../components/Layout";
import { Button } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Input } from "../components/ui/field";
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
      <PageTitle kicker="Plataforma local" title="Início" />
      <div className="grid gap-4 md:grid-cols-3">
        <Card>
          <CardHeader title="Em andamento" />
          <p className="font-mono text-2xl text-zinc-50">{active?.length ?? "—"}</p>
        </Card>
        <Card>
          <CardHeader title="Findings aguardando triagem" description="Candidatos ainda não revisados" />
          <p className="font-mono text-2xl text-zinc-50">{triage.data?.total ?? "—"}</p>
        </Card>
        <Card>
          <CardHeader title="Primeira vez?" />
          <a className="text-sm text-emerald-400 hover:underline" href={href("system")}>
            Verificar a instalação e rodar o laboratório →
          </a>
        </Card>
      </div>
      <Card>
        <CardHeader title="Avaliações recentes" />
        <ErrorText error={assessments.error} />
        {assessments.data?.length === 0 ? <Empty>Nenhuma avaliação ainda.</Empty> : null}
        <ul className="divide-y divide-zinc-800 text-sm">
          {assessments.data?.map((a) => (
            <li key={a.id} className="flex items-center gap-3 py-2">
              <a className="font-mono text-emerald-400 hover:underline" href={href("assessments", a.id)}>
                {a.id}
              </a>
              <AssessmentStateBadge state={a.state} />
              <span className="text-zinc-400">alvo {a.target_id}</span>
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
      <CardHeader title="Projetos" />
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
      {projects.data?.length === 0 ? <Empty>Nenhum projeto. Crie um abaixo.</Empty> : null}
      <form onSubmit={submit} className="mt-3 grid gap-3 md:grid-cols-[1fr_2fr_auto] md:items-end">
        <Field label="Identificador" hint="letras, números, ponto, hífen">
          {(fid) => <Input id={fid} required value={id} onChange={(e) => setId(e.target.value)} />}
        </Field>
        <Field label="Nome">
          {(fid) => <Input id={fid} required value={name} onChange={(e) => setName(e.target.value)} />}
        </Field>
        <Button type="submit" disabled={create.isPending}>
          Criar projeto
        </Button>
      </form>
      <div className="mt-2">
        <ErrorText error={create.error} />
      </div>
    </Card>
  );
}
