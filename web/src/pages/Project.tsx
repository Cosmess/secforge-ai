import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api, call } from "../api/client";
import { EnvironmentBadge } from "../components/labels";
import { Empty, PageTitle } from "../components/Layout";
import { Button } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Input, Select } from "../components/ui/field";
import { href } from "../lib/router";

type Channel = "browser" | "http" | "mcp" | "model";
type Environment = "lab" | "staging" | "production";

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
      <NewTarget projectId={id} />
    </>
  );
}

function NewTarget({ projectId }: { projectId: string }) {
  const queryClient = useQueryClient();
  const [form, setForm] = useState({
    id: "",
    name: "",
    channel: "http" as Channel,
    environment: "lab" as Environment,
    base_url: "",
    owner: "",
  });
  const create = useMutation({
    mutationFn: () => call(api.POST("/v1/targets", { body: { project_id: projectId, ...form } })),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["targets", projectId] });
      setForm((f) => ({ ...f, id: "", name: "", base_url: "" }));
    },
  });
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate();
  }

  return (
    <Card>
      <CardHeader
        title="Novo alvo"
        description="Credenciais nunca vão aqui: use segredos e referencie pelo nome (M4)."
      />
      <form onSubmit={submit} className="grid gap-3 md:grid-cols-3">
        <Field label="Identificador">
          {(fid) => <Input id={fid} required value={form.id} onChange={set("id")} />}
        </Field>
        <Field label="Nome">
          {(fid) => <Input id={fid} required value={form.name} onChange={set("name")} />}
        </Field>
        <Field label="Responsável (dono do sistema)">
          {(fid) => <Input id={fid} required value={form.owner} onChange={set("owner")} />}
        </Field>
        <Field label="Canal">
          {(fid) => (
            <Select id={fid} value={form.channel} onChange={set("channel")}>
              <option value="http">HTTP</option>
              <option value="browser">Browser</option>
              <option value="model">Modelo</option>
              <option value="mcp">MCP</option>
            </Select>
          )}
        </Field>
        <Field label="Ambiente" hint="Por enquanto a plataforma executa só alvos de laboratório.">
          {(fid) => (
            <Select id={fid} value={form.environment} onChange={set("environment")}>
              <option value="lab">Laboratório</option>
              <option value="staging">Staging</option>
              <option value="production">Produção autorizada</option>
            </Select>
          )}
        </Field>
        <Field label="URL base">
          {(fid) => <Input id={fid} required value={form.base_url} onChange={set("base_url")} />}
        </Field>
        <div className="md:col-span-3">
          <ErrorText error={create.error} />
          <Button type="submit" className="mt-2" disabled={create.isPending}>
            Criar alvo
          </Button>
        </div>
      </form>
    </Card>
  );
}
