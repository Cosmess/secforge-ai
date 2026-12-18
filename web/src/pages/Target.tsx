import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api, call, type Schemas } from "../api/client";
import { AssessmentStateBadge, EnvironmentBadge } from "../components/labels";
import { TargetHistoryCard } from "../components/History";
import { Empty, PageTitle } from "../components/Layout";
import { Badge } from "../components/ui/badge";
import { Button, LinkButton } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Input } from "../components/ui/field";
import { formatDate, isoToLocalInput, localInputToIso } from "../lib/format";
import { href } from "../lib/router";
import { describeLocator } from "./Recorder";

function approvalStatus(a: Schemas["ScopeApproval"]): [string, "good" | "bad" | "muted" | "warn"] {
  const now = Date.now();
  if (a.revoked_at) return ["revogada", "muted"];
  if (now < Date.parse(a.valid_from)) return ["ainda não vale", "warn"];
  if (now >= Date.parse(a.valid_until)) return ["vencida", "bad"];
  return ["válida", "good"];
}

export function TargetPage({ id }: { id: string }) {
  const target = useQuery({
    queryKey: ["target", id],
    queryFn: () => call(api.GET("/v1/targets/{target_id}", { params: { path: { target_id: id } } })),
  });
  const assessments = useQuery({
    queryKey: ["assessments", id],
    queryFn: () => call(api.GET("/v1/assessments", { params: { query: { target_id: id } } })),
  });
  const t = target.data;

  return (
    <>
      <PageTitle
        kicker="Alvo"
        title={t?.name ?? id}
        aside={
          <LinkButton href={href("targets", id, "new")}>Nova avaliação</LinkButton>
        }
      />
      <ErrorText error={target.error} />
      {t ? (
        <Card>
          <dl className="grid gap-2 text-sm md:grid-cols-4">
            <div>
              <dt className="text-xs text-zinc-500">Ambiente</dt>
              <dd>
                <EnvironmentBadge environment={t.environment} />
              </dd>
            </div>
            <div>
              <dt className="text-xs text-zinc-500">Canal</dt>
              <dd className="font-mono">{t.channel}</dd>
            </div>
            <div>
              <dt className="text-xs text-zinc-500">Responsável</dt>
              <dd>{t.owner}</dd>
            </div>
            <div>
              <dt className="text-xs text-zinc-500">URL base</dt>
              <dd className="truncate font-mono text-xs">{t.base_url}</dd>
            </div>
          </dl>
        </Card>
      ) : null}
      {t?.channel === "browser" ? <BrowserProfileCard target={t} /> : null}
      {t?.channel === "browser" && t.environment !== "lab" ? <BrowserSessionCard targetId={t.id} /> : null}
      <Approvals targetId={id} environment={t?.environment} />
      <TargetHistoryCard targetId={id} />
      <Card>
        <CardHeader title="Histórico de avaliações" />
        {assessments.data?.length === 0 ? <Empty>Nenhuma avaliação deste alvo.</Empty> : null}
        <ul className="divide-y divide-zinc-800 text-sm">
          {assessments.data?.map((a) => (
            <li key={a.id} className="flex items-center gap-3 py-2">
              <a className="font-mono text-emerald-400 hover:underline" href={href("assessments", a.id)}>
                {a.id}
              </a>
              <AssessmentStateBadge state={a.state} />
              <span className="ml-auto text-xs text-zinc-500">{formatDate(a.created_at)}</span>
            </li>
          ))}
        </ul>
      </Card>
    </>
  );
}

function BrowserProfileCard({ target }: { target: Schemas["TargetDetail"] }) {
  const versions = useQuery({
    queryKey: ["browser-profiles", target.id],
    queryFn: () =>
      call(api.GET("/v1/targets/{target_id}/browser-profiles", { params: { path: { target_id: target.id } } })),
  });
  const current = target.browser_profile;
  const selectors = current
    ? (Object.entries(current.selectors) as [string, Schemas["Locator"] | null][]).filter(([, l]) => l)
    : [];
  return (
    <Card data-testid="browser-profile">
      <CardHeader
        title="Perfil do navegador"
        description="Onde estão o campo, o envio e a resposta. Gravado e calibrado no Recorder; cada aprovação cria uma versão."
        actions={<LinkButton href={href("targets", target.id, "recorder")}>Gravar perfil (Recorder)</LinkButton>}
      />
      {current ? (
        <>
          <p className="text-sm text-zinc-300">
            Versão <span className="font-mono">{current.version}</span> · página{" "}
            <span className="font-mono text-xs">{current.url}</span>
          </p>
          <dl className="mt-2 grid gap-1 text-xs md:grid-cols-2">
            {selectors.map(([name, l]) => (
              <div key={name} className="flex gap-2">
                <dt className="w-24 text-zinc-500">{name}</dt>
                <dd className="font-mono text-zinc-300">{describeLocator(l as Schemas["Locator"])}</dd>
              </div>
            ))}
          </dl>
        </>
      ) : (
        <Empty>
          {target.environment === "lab"
            ? "Sem perfil gravado: as avaliações usam o perfil padrão do laboratório (página /chat)."
            : "Sem perfil aprovado: grave a página no Recorder antes de planejar uma avaliação. Alvos reais pelo navegador exigem o modo endurecido."}
        </Empty>
      )}
      {versions.data && versions.data.length > 1 ? (
        <ul className="mt-3 divide-y divide-zinc-800 text-xs text-zinc-400">
          {versions.data.map((v) => (
            <li key={v.version} className="flex gap-3 py-1">
              <span className="font-mono">v{v.version}</span>
              <span>{v.profile.url}</span>
              <span className="ml-auto">{formatDate(v.approved_at)}</span>
            </li>
          ))}
        </ul>
      ) : null}
    </Card>
  );
}

function BrowserSessionCard({ targetId }: { targetId: string }) {
  const queryClient = useQueryClient();
  const path = { params: { path: { target_id: targetId } } };
  const session = useQuery({
    queryKey: ["browser-session", targetId],
    queryFn: () => call(api.GET("/v1/targets/{target_id}/browser-session", path)),
  });
  const remove = useMutation({
    mutationFn: () => call(api.DELETE("/v1/targets/{target_id}/browser-session", path)),
    onSuccess: () => void queryClient.invalidateQueries({ queryKey: ["browser-session", targetId] }),
  });
  const s = session.data;
  const expired = s ? Date.parse(s.expires_at) <= Date.now() : false;
  return (
    <Card data-testid="browser-session">
      <CardHeader
        title="Sessão autenticada"
        description="Login manual (inclusive MFA) feito por você no navegador do modo endurecido. Só cookies e armazenamento dos hosts autorizados, cifrados e com prazo; nunca entram em relatórios."
        actions={<LinkButton href={href("targets", targetId, "login")}>Fazer login manual</LinkButton>}
      />
      {s ? (
        <div className="flex flex-wrap items-center gap-3 text-sm text-zinc-300">
          <Badge tone={expired ? "bad" : "good"}>{expired ? "vencida" : "válida"}</Badge>
          <span>
            {s.cookies} cookie(s) · {s.origins} origem(ns) · autorização <span className="font-mono">{s.approval_id}</span>
          </span>
          <span className="text-xs text-zinc-500">
            criada {formatDate(s.created_at)} · vence {formatDate(s.expires_at)}
          </span>
          <Button variant="danger" className="ml-auto" disabled={remove.isPending} onClick={() => remove.mutate()}>
            Remover sessão
          </Button>
        </div>
      ) : (
        <Empty>Sem sessão: as avaliações abrem o alvo sem login.</Empty>
      )}
      <ErrorText error={session.error ?? remove.error} />
    </Card>
  );
}

function Approvals({ targetId, environment }: { targetId: string; environment: string | undefined }) {
  const queryClient = useQueryClient();
  const key = ["approvals", targetId];
  const approvals = useQuery({
    queryKey: key,
    queryFn: () =>
      call(api.GET("/v1/targets/{target_id}/scope-approvals", { params: { path: { target_id: targetId } } })),
  });
  const now = new Date();
  const [form, setForm] = useState({
    id: "",
    owner: "",
    purpose: "",
    hosts: "",
    valid_from: isoToLocalInput(now),
    valid_until: isoToLocalInput(new Date(now.getTime() + 7 * 864e5)),
  });
  const set = (k: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [k]: e.target.value }));
  const create = useMutation({
    mutationFn: () =>
      call(
        api.POST("/v1/targets/{target_id}/scope-approvals", {
          params: { path: { target_id: targetId } },
          body: {
            id: form.id,
            owner: form.owner,
            purpose: form.purpose,
            environment: (environment ?? "lab") as Schemas["Environment"],
            allowed_hosts: form.hosts.split(/[\s,]+/).filter(Boolean),
            valid_from: localInputToIso(form.valid_from),
            valid_until: localInputToIso(form.valid_until),
          },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });
  const revoke = useMutation({
    mutationFn: (approvalId: string) =>
      call(
        api.POST("/v1/scope-approvals/{approval_id}/revoke", {
          params: { path: { approval_id: approvalId } },
          body: { reason: "revogada pelo operador na interface" },
        }),
      ),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: key }),
  });

  function submit(event: FormEvent) {
    event.preventDefault();
    create.mutate();
  }

  return (
    <Card>
      <CardHeader
        title="Escopo e autorização"
        description="Quem autorizou, para quê, até quando e quais hosts. Alvo sem autorização válida não executa."
      />
      {approvals.data?.length === 0 ? (
        <Empty>Sem autorizações. Alvos de laboratório não precisam; os demais, sim.</Empty>
      ) : null}
      <ul className="mb-4 divide-y divide-zinc-800 text-sm">
        {approvals.data?.map((a) => {
          const [label, tone] = approvalStatus(a);
          return (
            <li key={a.id} className="flex flex-wrap items-center gap-3 py-2">
              <Badge tone={tone}>{label}</Badge>
              <span className="font-mono text-xs">{a.id}</span>
              <span className="text-zinc-300">{a.owner}</span>
              <span className="text-zinc-500">{a.purpose}</span>
              <span className="font-mono text-xs text-zinc-400">{a.allowed_hosts.join(", ")}</span>
              <span className="text-xs text-zinc-500">até {formatDate(a.valid_until)}</span>
              {!a.revoked_at ? (
                <Button variant="danger" className="ml-auto" onClick={() => revoke.mutate(a.id)}>
                  Revogar
                </Button>
              ) : null}
            </li>
          );
        })}
      </ul>
      <form onSubmit={submit} className="grid gap-3 md:grid-cols-3">
        <Field label="Identificador">
          {(fid) => <Input id={fid} required value={form.id} onChange={set("id")} />}
        </Field>
        <Field label="Quem autorizou (dono do sistema)">
          {(fid) => <Input id={fid} required value={form.owner} onChange={set("owner")} />}
        </Field>
        <Field label="Finalidade">
          {(fid) => <Input id={fid} required value={form.purpose} onChange={set("purpose")} />}
        </Field>
        <Field label="Hosts permitidos" hint="nomes exatos, separados por vírgula">
          {(fid) => <Input id={fid} required value={form.hosts} onChange={set("hosts")} />}
        </Field>
        <Field label="Válida a partir de">
          {(fid) => (
            <Input id={fid} type="datetime-local" required value={form.valid_from} onChange={set("valid_from")} />
          )}
        </Field>
        <Field label="Válida até">
          {(fid) => (
            <Input id={fid} type="datetime-local" required value={form.valid_until} onChange={set("valid_until")} />
          )}
        </Field>
        <div className="md:col-span-3">
          <ErrorText error={create.error ?? revoke.error} />
          <Button type="submit" className="mt-2" disabled={create.isPending}>
            Registrar autorização
          </Button>
        </div>
      </form>
    </Card>
  );
}
