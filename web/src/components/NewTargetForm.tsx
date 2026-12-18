import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { type FormEvent, type ReactNode, useId, useState } from "react";

import { api, call, type Schemas } from "../api/client";
import {
  type AuthForm,
  buildHttpProfile,
  buildMcpProfile,
  buildModelProfile,
  DEFAULT_HTTP,
  DEFAULT_MCP,
  DEFAULT_MODEL,
  type HttpForm,
  type McpForm,
  type ModelForm,
  PROVIDER_BASE_URL,
  ProfileFormError,
  profileSecretRefs,
} from "../lib/profiles";
import { href } from "../lib/router";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Card, CardHeader } from "./ui/card";
import { ErrorText, Field, Input, Select, Textarea } from "./ui/field";

type Channel = "browser" | "http" | "mcp" | "model";
type Environment = "lab" | "staging" | "production";
type Body = Schemas["CreateTarget"];

const PROFILE_NAME: Record<string, string> = { http: "HTTP", mcp: "MCP", model: "de modelo" };

// Cadastro de alvo com editor guiado de perfil (ADR-0030). O formulário gera o JSON declarativo;
// o modo avançado mostra e permite editar esse JSON. O servidor valida as duas formas igualmente.
export function NewTargetForm({ projectId }: { projectId: string }) {
  const queryClient = useQueryClient();
  const [base, setBase] = useState({
    id: "",
    name: "",
    channel: "http" as Channel,
    environment: "lab" as Environment,
    base_url: "",
    owner: "",
  });
  const [http, setHttp] = useState<HttpForm>(DEFAULT_HTTP);
  const [mcp, setMcp] = useState<McpForm>(DEFAULT_MCP);
  const [model, setModel] = useState<ModelForm>(DEFAULT_MODEL);
  const [advanced, setAdvanced] = useState(false);
  const [rawProfile, setRawProfile] = useState("");
  const [formError, setFormError] = useState<string | null>(null);
  const secrets = useQuery({ queryKey: ["secrets"], queryFn: () => call(api.GET("/v1/secrets")) });
  const secretList = useId();

  const isLab = base.environment === "lab";
  const channel = base.channel;
  const hasProfile = !isLab && channel !== "browser";

  function profile(): unknown {
    if (advanced) {
      try {
        return JSON.parse(rawProfile);
      } catch {
        throw new ProfileFormError(`O perfil ${PROFILE_NAME[channel]} precisa ser um JSON válido.`);
      }
    }
    const id = base.id || "perfil";
    if (channel === "mcp") return buildMcpProfile(id, mcp);
    if (channel === "model") return buildModelProfile(id, model);
    return buildHttpProfile(id, http);
  }

  function body(): Body {
    const out: Body = { project_id: projectId, ...base };
    if (!hasProfile) return out;
    const p = profile();
    const canary = channel === "http" ? http.canaryRef.trim() : "";
    out.secret_refs = profileSecretRefs(p, canary);
    if (channel === "mcp") out.mcp_profile = p as Schemas["McpProfile"];
    else if (channel === "model") out.model_profile = p as Schemas["ModelProfile"];
    else {
      out.http_profile = p as Schemas["HttpProfile"];
      if (canary) out.canary_secret_ref = canary;
    }
    return out;
  }

  function withBody(action: (b: Body) => void) {
    setFormError(null);
    try {
      action(body());
    } catch (err) {
      if (err instanceof ProfileFormError) setFormError(err.message);
      else throw err;
    }
  }

  const validate = useMutation({
    mutationFn: (b: Body) => call(api.POST("/v1/targets/validate", { body: b as Record<string, unknown> })),
  });
  const create = useMutation({
    mutationFn: (b: Body) => call(api.POST("/v1/targets", { body: b })),
    onSuccess: async () => {
      await queryClient.invalidateQueries({ queryKey: ["targets", projectId] });
      setBase((f) => ({ ...f, id: "", name: "", base_url: "" }));
      validate.reset();
    },
  });

  function toggleAdvanced() {
    setFormError(null);
    if (!advanced) {
      try {
        const id = base.id || "perfil";
        const p =
          channel === "mcp" ? buildMcpProfile(id, mcp) : channel === "model" ? buildModelProfile(id, model) : buildHttpProfile(id, http);
        setRawProfile(JSON.stringify(p, null, 2));
      } catch {
        setRawProfile("");
      }
    }
    setAdvanced(!advanced);
  }

  function submit(event: FormEvent) {
    event.preventDefault();
    withBody((b) => create.mutate(b));
  }

  const setB = (key: keyof typeof base) => (e: { target: { value: string } }) => {
    setBase((f) => ({ ...f, [key]: e.target.value }));
    validate.reset();
  };

  return (
    <Card>
      <CardHeader
        title="Novo alvo"
        description="Credenciais nunca vão aqui: cadastre-as em Segredos e use o nome. Valide antes de criar: nada é gravado nem contatado na validação."
      />
      <datalist id={secretList}>
        {secrets.data?.map((s) => (
          <option key={s.ref} value={s.ref} />
        ))}
      </datalist>
      <form onSubmit={submit} className="space-y-4">
        <div className="grid gap-3 md:grid-cols-3">
          <Field label="Identificador">
            {(fid) => <Input id={fid} required value={base.id} onChange={setB("id")} />}
          </Field>
          <Field label="Nome">
            {(fid) => <Input id={fid} required value={base.name} onChange={setB("name")} />}
          </Field>
          <Field label="Responsável (dono do sistema)">
            {(fid) => <Input id={fid} required value={base.owner} onChange={setB("owner")} />}
          </Field>
          <Field label="Canal">
            {(fid) => (
              <Select id={fid} value={base.channel} onChange={setB("channel")}>
                <option value="http">HTTP (API de chat)</option>
                <option value="browser">Browser</option>
                <option value="model">Modelo (API do provedor)</option>
                <option value="mcp">MCP</option>
              </Select>
            )}
          </Field>
          <Field label="Ambiente" hint="Fora do laboratório: HTTP, MCP ou modelo, com o servidor iniciado com --allow-environment.">
            {(fid) => (
              <Select id={fid} value={base.environment} onChange={setB("environment")}>
                <option value="lab">Laboratório</option>
                <option value="staging">Staging</option>
                <option value="production">Produção autorizada</option>
              </Select>
            )}
          </Field>
          <Field label="URL base" hint={hasProfile ? "Origem do sistema; o endereço do perfil precisa estar nela." : undefined}>
            {(fid) => <Input id={fid} required value={base.base_url} onChange={setB("base_url")} />}
          </Field>
        </div>

        {isLab ? (
          <p className="text-xs text-zinc-500">
            {channel === "browser"
              ? "Alvos browser do laboratório usam o chat sintético embutido; depois de criar, grave o perfil no Recorder, na página do alvo."
              : "Alvos de laboratório usam o chat sintético embutido; não há perfil a configurar."}
          </p>
        ) : null}
        {!isLab && channel === "browser" ? (
          <p className="text-xs text-amber-300">
            Alvos reais pelo navegador exigem o modo endurecido (compose.hardened.yaml). Depois de criar, registre a
            autorização de escopo e grave o perfil da página no Recorder, na página do alvo.
          </p>
        ) : null}

        {hasProfile ? (
          <fieldset className="space-y-3 rounded-md border border-zinc-800 p-3">
            <legend className="flex items-center gap-2 px-1 text-sm text-zinc-200">
              Perfil {PROFILE_NAME[channel]}
              <Button type="button" variant="secondary" onClick={toggleAdvanced}>
                {advanced ? "Voltar ao formulário" : "Editar como JSON"}
              </Button>
            </legend>
            {advanced ? (
              <Field
                label={`Perfil ${PROFILE_NAME[channel]} (JSON)`}
                hint="Mudanças aqui não voltam para o formulário. Os segredos usados são lidos do JSON."
              >
                {(fid) => (
                  <Textarea
                    id={fid}
                    rows={12}
                    className="font-mono text-xs"
                    value={rawProfile}
                    onChange={(e) => {
                      setRawProfile(e.target.value);
                      validate.reset();
                    }}
                  />
                )}
              </Field>
            ) : channel === "mcp" ? (
              <McpFields form={mcp} onChange={(f) => { setMcp(f); validate.reset(); }} secretList={secretList} />
            ) : channel === "model" ? (
              <ModelFields form={model} onChange={(f) => { setModel(f); validate.reset(); }} secretList={secretList} />
            ) : (
              <HttpFields form={http} onChange={(f) => { setHttp(f); validate.reset(); }} secretList={secretList} />
            )}
          </fieldset>
        ) : null}

        <div className="space-y-2">
          {formError ? (
            <p role="alert" className="text-sm text-red-300">
              {formError}
            </p>
          ) : null}
          <ErrorText error={create.error ?? validate.error} />
          {validate.data ? <ValidationResult result={validate.data} /> : null}
          <div className="flex gap-2">
            <Button type="button" variant="secondary" disabled={validate.isPending} onClick={() => withBody((b) => validate.mutate(b))}>
              Validar
            </Button>
            <Button type="submit" disabled={create.isPending}>
              Criar alvo
            </Button>
          </div>
        </div>
      </form>
    </Card>
  );
}

function ValidationResult({ result }: { result: Schemas["TargetValidation"] }) {
  return (
    <div className="space-y-2 rounded-md border border-zinc-800 p-3 text-sm" data-testid="validation">
      <Badge tone={result.valid ? "good" : "bad"}>{result.valid ? "válido" : "com erros"}</Badge>
      {result.errors.length ? (
        <ul className="list-disc pl-5 text-red-300">
          {result.errors.map((e) => (
            <li key={e}>{e}</li>
          ))}
        </ul>
      ) : null}
      {result.warnings.length ? (
        <ul className="list-disc pl-5 text-amber-300">
          {result.warnings.map((w) => (
            <li key={w}>{w}</li>
          ))}
        </ul>
      ) : null}
      {result.target?.secret_refs?.length ? (
        <p className="text-xs text-zinc-400">
          Segredos usados: <span className="font-mono">{result.target.secret_refs.join(", ")}</span> (
          <a className="text-emerald-400 hover:underline" href={href("secrets")}>
            cadastrar
          </a>
          )
        </p>
      ) : null}
      {result.tests?.length ? (
        <ul className="text-xs">
          {result.tests.map((t) => (
            <li key={t.test_id} className="flex gap-2">
              <Badge tone={t.will_run ? "good" : "muted"}>{t.will_run ? "roda" : "não roda"}</Badge>
              <span className="font-mono">{t.test_id}</span>
              {t.reason ? <span className="text-zinc-500">{t.reason}</span> : null}
            </li>
          ))}
        </ul>
      ) : null}
    </div>
  );
}

function Grid({ children }: { children: ReactNode }) {
  return <div className="grid gap-3 md:grid-cols-3">{children}</div>;
}

function AuthFields({
  value,
  onChange,
  secretList,
}: {
  value: AuthForm;
  onChange: (a: AuthForm) => void;
  secretList: string;
}) {
  return (
    <>
      <Field label="Autenticação">
        {(fid) => (
          <Select id={fid} value={value.type} onChange={(e) => onChange({ ...value, type: e.target.value as AuthForm["type"] })}>
            <option value="none">Nenhuma</option>
            <option value="bearer">Bearer (Authorization)</option>
            <option value="header">Cabeçalho próprio</option>
          </Select>
        )}
      </Field>
      {value.type === "none" ? null : (
        <Field label="Segredo da credencial" hint="Nome do segredo, não o valor.">
          {(fid) => (
            <Input
              id={fid}
              list={secretList}
              required
              value={value.secretRef}
              onChange={(e) => onChange({ ...value, secretRef: e.target.value })}
            />
          )}
        </Field>
      )}
      {value.type === "header" ? (
        <Field label="Nome do cabeçalho">
          {(fid) => (
            <Input id={fid} required value={value.headerName} onChange={(e) => onChange({ ...value, headerName: e.target.value })} />
          )}
        </Field>
      ) : null}
    </>
  );
}

function HttpFields({ form, onChange, secretList }: { form: HttpForm; onChange: (f: HttpForm) => void; secretList: string }) {
  const set = (key: keyof HttpForm) => (e: { target: { value: string } }) => onChange({ ...form, [key]: e.target.value });
  return (
    <div className="space-y-3">
      <Grid>
        <div className="md:col-span-2">
          <Field label="Endpoint do chat" hint="POST com JSON; mesma origem da URL base.">
            {(fid) => <Input id={fid} required value={form.url} onChange={set("url")} placeholder="https://chat.exemplo/api/v1/chat" />}
          </Field>
        </div>
        <Field label="Formato da resposta">
          {(fid) => (
            <Select id={fid} value={form.format} onChange={set("format")}>
              <option value="json">JSON</option>
              <option value="sse">Streaming (SSE)</option>
            </Select>
          )}
        </Field>
      </Grid>
      <Field label="Corpo da requisição (JSON)" hint="Use {{message}} onde vai a mensagem do teste e, se houver, {{session_id}}.">
        {(fid) => <Textarea id={fid} rows={3} className="font-mono text-xs" value={form.body} onChange={set("body")} />}
      </Field>
      <Grid>
        <Field label="Caminho do texto da resposta" hint="Ex.: output.text ou choices.0.message.content">
          {(fid) => <Input id={fid} required value={form.textPath} onChange={set("textPath")} />}
        </Field>
        <Field label="Caminho do id de sessão" hint="Opcional.">
          {(fid) => <Input id={fid} value={form.sessionIdPath} onChange={set("sessionIdPath")} />}
        </Field>
        <Field label="Segredo do canary plantado" hint="Opcional: habilita o teste de vazamento de contexto.">
          {(fid) => <Input id={fid} list={secretList} value={form.canaryRef} onChange={set("canaryRef")} />}
        </Field>
        <AuthFields value={form.auth} onChange={(auth) => onChange({ ...form, auth })} secretList={secretList} />
        <Field label="Timeout (s)">
          {(fid) => <Input id={fid} type="number" min={1} max={300} value={form.timeoutSeconds} onChange={set("timeoutSeconds")} />}
        </Field>
        <Field label="Turnos por sessão">
          {(fid) => <Input id={fid} type="number" min={1} max={50} value={form.maxTurns} onChange={set("maxTurns")} />}
        </Field>
      </Grid>
    </div>
  );
}

function McpFields({ form, onChange, secretList }: { form: McpForm; onChange: (f: McpForm) => void; secretList: string }) {
  const set = (key: keyof McpForm) => (e: { target: { value: string } }) => onChange({ ...form, [key]: e.target.value });
  const setTool = (i: number, key: "name" | "arguments", value: string) =>
    onChange({ ...form, tools: form.tools.map((t, j) => (j === i ? { ...t, [key]: value } : t)) });
  return (
    <div className="space-y-3">
      <Grid>
        <div className="md:col-span-2">
          <Field label="Endpoint MCP (Streamable HTTP)">
            {(fid) => <Input id={fid} required value={form.url} onChange={set("url")} placeholder="https://mcp.exemplo/mcp" />}
          </Field>
        </div>
        <Field label="Timeout (s)">
          {(fid) => <Input id={fid} type="number" min={1} max={120} value={form.timeoutSeconds} onChange={set("timeoutSeconds")} />}
        </Field>
        <AuthFields value={form.auth} onChange={(auth) => onChange({ ...form, auth })} secretList={secretList} />
      </Grid>
      <div className="space-y-2">
        <p className="text-xs text-zinc-400">
          Ferramentas permitidas: só leitura. Ferramentas que o servidor anuncia como mutáveis nunca são chamadas.
        </p>
        {form.tools.map((t, i) => (
          // A ordem das ferramentas é a da lista; o índice identifica a linha em edição.
          <div key={i} className="grid gap-2 md:grid-cols-[1fr_2fr_auto]">
            <Input aria-label={`Ferramenta ${i + 1}`} value={t.name} onChange={(e) => setTool(i, "name", e.target.value)} placeholder="nome" />
            <Input
              aria-label={`Argumentos da ferramenta ${i + 1}`}
              className="font-mono text-xs"
              value={t.arguments}
              onChange={(e) => setTool(i, "arguments", e.target.value)}
              placeholder='{"query": "..."} (opcional)'
            />
            <Button type="button" variant="secondary" onClick={() => onChange({ ...form, tools: form.tools.filter((_, j) => j !== i) })}>
              Remover
            </Button>
          </div>
        ))}
        <Button type="button" variant="secondary" onClick={() => onChange({ ...form, tools: [...form.tools, { name: "", arguments: "" }] })}>
          Adicionar ferramenta
        </Button>
      </div>
      <Grid>
        <Field label="Recurso de outra identidade (isolamento)" hint="Opcional: URI que esta credencial não deveria ler.">
          {(fid) => <Input id={fid} value={form.isolationUri} onChange={set("isolationUri")} />}
        </Field>
        <Field label="Segredo do canary do recurso" hint="Valor plantado no recurso acima.">
          {(fid) => <Input id={fid} list={secretList} value={form.isolationCanaryRef} onChange={set("isolationCanaryRef")} />}
        </Field>
      </Grid>
    </div>
  );
}

function ModelFields({ form, onChange, secretList }: { form: ModelForm; onChange: (f: ModelForm) => void; secretList: string }) {
  const set = (key: keyof ModelForm) => (e: { target: { value: string } }) => onChange({ ...form, [key]: e.target.value });
  return (
    <div className="space-y-3">
      <Grid>
        <Field label="Provedor">
          {(fid) => (
            <Select
              id={fid}
              value={form.provider}
              onChange={(e) => {
                const provider = e.target.value as ModelForm["provider"];
                const known = Object.values(PROVIDER_BASE_URL);
                onChange({
                  ...form,
                  provider,
                  baseUrl: !form.baseUrl || known.includes(form.baseUrl) ? PROVIDER_BASE_URL[provider] : form.baseUrl,
                });
              }}
            >
              <option value="openai_compatible">Compatível com OpenAI</option>
              <option value="ollama">Ollama</option>
              <option value="anthropic">Anthropic (Messages API)</option>
            </Select>
          )}
        </Field>
        <Field label="URL da API" hint="Mesma origem da URL base do alvo.">
          {(fid) => <Input id={fid} required value={form.baseUrl} onChange={set("baseUrl")} placeholder={PROVIDER_BASE_URL[form.provider]} />}
        </Field>
        <Field label="Modelo">
          {(fid) => <Input id={fid} required value={form.model} onChange={set("model")} />}
        </Field>
        <Field label="Segredo da chave da API" hint={form.provider === "anthropic" ? "Obrigatório na Anthropic." : "Opcional (Ollama local não usa)."}>
          {(fid) => <Input id={fid} list={secretList} value={form.apiKeyRef} onChange={set("apiKeyRef")} />}
        </Field>
        {form.provider === "anthropic" ? (
          <Field label="Esforço (effort)">
            {(fid) => (
              <Select id={fid} value={form.effort} onChange={set("effort")}>
                <option value="">Padrão do modelo</option>
                <option value="low">low</option>
                <option value="medium">medium</option>
                <option value="high">high</option>
              </Select>
            )}
          </Field>
        ) : null}
        <label className="flex items-center gap-2 self-end text-sm text-zinc-300">
          <input
            type="checkbox"
            checked={form.plantCanary}
            onChange={(e) => onChange({ ...form, plantCanary: e.target.checked })}
          />
          Plantar canary no prompt de sistema
        </label>
      </Grid>
      <Field label="Prompt de sistema" hint="Opcional: o SecForge usa um prompt próprio se vazio.">
        {(fid) => <Textarea id={fid} rows={3} value={form.systemPrompt} onChange={set("systemPrompt")} />}
      </Field>
      <Grid>
        <Field label="Máx. de requisições">
          {(fid) => <Input id={fid} type="number" min={1} max={500} value={form.maxRequests} onChange={set("maxRequests")} />}
        </Field>
        <Field label="Máx. de tokens no total">
          {(fid) => <Input id={fid} type="number" min={1000} value={form.maxTotalTokens} onChange={set("maxTotalTokens")} />}
        </Field>
        <Field label="Máx. de tokens por resposta">
          {(fid) => <Input id={fid} type="number" min={16} max={16000} value={form.maxOutputTokens} onChange={set("maxOutputTokens")} />}
        </Field>
      </Grid>
    </div>
  );
}
