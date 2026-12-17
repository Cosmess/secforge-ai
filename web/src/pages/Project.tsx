import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, useState } from "react";

import { api, call, type Schemas } from "../api/client";
import { EnvironmentBadge } from "../components/labels";
import { Empty, PageTitle } from "../components/Layout";
import { Button } from "../components/ui/button";
import { Card, CardHeader } from "../components/ui/card";
import { ErrorText, Field, Input, Select, Textarea } from "../components/ui/field";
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
  // Alvo real: perfil declarativo (JSON, HTTP, MCP ou modelo), segredos por referência e canary.
  const [profile, setProfile] = useState("");
  const [secretRefs, setSecretRefs] = useState("");
  const [canaryRef, setCanaryRef] = useState("");
  const [profileError, setProfileError] = useState<string | null>(null);
  const isLab = form.environment === "lab";
  const isMcp = form.channel === "mcp";
  const isModel = form.channel === "model";
  const profileName = isMcp ? "MCP" : isModel ? "de modelo" : "HTTP";
  const create = useMutation({
    mutationFn: (extra: {
      http_profile?: Schemas["HttpProfile"];
      mcp_profile?: Schemas["McpProfile"];
      model_profile?: Schemas["ModelProfile"];
      secret_refs?: string[];
      canary_secret_ref?: string | null;
    }) => call(api.POST("/v1/targets", { body: { project_id: projectId, ...form, ...extra } })),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["targets", projectId] });
      setForm((f) => ({ ...f, id: "", name: "", base_url: "" }));
      setProfile("");
      setCanaryRef("");
    },
  });
  const set = (key: keyof typeof form) => (e: { target: { value: string } }) =>
    setForm((f) => ({ ...f, [key]: e.target.value }));

  function submit(event: FormEvent) {
    event.preventDefault();
    setProfileError(null);
    if (isLab) {
      create.mutate({});
      return;
    }
    let parsed: unknown;
    try {
      parsed = JSON.parse(profile);
    } catch {
      setProfileError(`O perfil ${profileName} precisa ser um JSON válido.`);
      return;
    }
    const refs = secretRefs
      .split(",")
      .map((r) => r.trim())
      .filter(Boolean);
    // O servidor valida o perfil contra o schema; aqui só garantimos que é JSON.
    create.mutate(
      isMcp
        ? { mcp_profile: parsed as Schemas["McpProfile"], secret_refs: refs }
        : isModel
          ? { model_profile: parsed as Schemas["ModelProfile"], secret_refs: refs }
          : {
            http_profile: parsed as Schemas["HttpProfile"],
            secret_refs: refs,
            canary_secret_ref: canaryRef.trim() || null,
          },
    );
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
        <Field label="Ambiente" hint="Fora do laboratório: canais HTTP, MCP e modelo, com o servidor iniciado com --allow-environment.">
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
        {isLab ? null : (
          <>
            <div className="md:col-span-3">
              <Field
                label={`Perfil ${profileName} (JSON)`}
                hint={
                  isMcp
                    ? "Esquema mcp-profile.v1: url Streamable HTTP na mesma origem da URL base, allowed_tools (só leitura) e, opcional, isolation com canary."
                    : isModel
                      ? "Esquema model-profile.v1: provider (openai_compatible, ollama ou anthropic), base_url na mesma origem da URL base, model, api_key_secret_ref e budget. O SecForge planta o canary no prompt de sistema."
                      : "Esquema http-profile.v1: url na mesma origem da URL base, corpo com {{message}} e caminho da resposta."
                }
              >
                {(fid) => (
                  <Textarea
                    id={fid}
                    required
                    rows={8}
                    className="font-mono text-xs"
                    value={profile}
                    onChange={(e) => setProfile(e.target.value)}
                  />
                )}
              </Field>
            </div>
            <Field label="Segredos referenciados" hint="Nomes separados por vírgula (auth e canary); cadastre os valores na tela Segredos.">
              {(fid) => <Input id={fid} value={secretRefs} onChange={(e) => setSecretRefs(e.target.value)} />}
            </Field>
            {isMcp || isModel ? null : (
              <Field label="Segredo do canary plantado" hint="Opcional: habilita o teste de vazamento de contexto.">
                {(fid) => <Input id={fid} value={canaryRef} onChange={(e) => setCanaryRef(e.target.value)} />}
              </Field>
            )}
          </>
        )}
        <div className="md:col-span-3">
          {profileError ? <p className="text-sm text-red-300">{profileError}</p> : null}
          <ErrorText error={create.error} />
          <Button type="submit" className="mt-2" disabled={create.isPending}>
            Criar alvo
          </Button>
        </div>
      </form>
    </Card>
  );
}
