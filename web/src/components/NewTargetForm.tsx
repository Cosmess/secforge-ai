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
import { type MessageKey, rich, t } from "../i18n";
import { href } from "../lib/router";
import { Badge } from "./ui/badge";
import { Button } from "./ui/button";
import { Card, CardHeader } from "./ui/card";
import { ErrorText, Field, Input, Select, Textarea } from "./ui/field";

type Channel = "browser" | "http" | "mcp" | "model";
type Environment = "lab" | "staging" | "production";
type Body = Schemas["CreateTarget"];

// Chaves (não textos): o rótulo é traduzido no render, no idioma atual.
type ProfileChannel = "http" | "mcp" | "model";
const PROFILE_LEGEND: Record<ProfileChannel, MessageKey> = {
  http: "target.form.profileHttp",
  mcp: "target.form.profileMcp",
  model: "target.form.profileModel",
};
const PROFILE_JSON: Record<ProfileChannel, MessageKey> = {
  http: "target.form.profileJsonHttp",
  mcp: "target.form.profileJsonMcp",
  model: "target.form.profileJsonModel",
};
const PROFILE_INVALID: Record<ProfileChannel, MessageKey> = {
  http: "target.form.profileInvalidHttp",
  mcp: "target.form.profileInvalidMcp",
  model: "target.form.profileInvalidModel",
};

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
        throw new ProfileFormError(t(PROFILE_INVALID[channel as ProfileChannel]));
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
        title={t("target.form.title")}
        description={t("target.form.description")}
      />
      <datalist id={secretList}>
        {secrets.data?.map((s) => (
          <option key={s.ref} value={s.ref} />
        ))}
      </datalist>
      <form onSubmit={submit} className="space-y-4">
        <div className="grid gap-3 md:grid-cols-3">
          <Field label={t("target.form.id")}>
            {(fid) => <Input id={fid} required value={base.id} onChange={setB("id")} />}
          </Field>
          <Field label={t("target.form.name")}>
            {(fid) => <Input id={fid} required value={base.name} onChange={setB("name")} />}
          </Field>
          <Field label={t("target.form.owner")}>
            {(fid) => <Input id={fid} required value={base.owner} onChange={setB("owner")} />}
          </Field>
          <Field label={t("target.form.channel")}>
            {(fid) => (
              <Select id={fid} value={base.channel} onChange={setB("channel")}>
                <option value="http">{t("target.form.channelHttp")}</option>
                <option value="browser">{t("target.form.channelBrowser")}</option>
                <option value="model">{t("target.form.channelModel")}</option>
                <option value="mcp">MCP</option>
              </Select>
            )}
          </Field>
          <Field label={t("target.form.environment")} hint={t("target.form.environmentHint")}>
            {(fid) => (
              <Select id={fid} value={base.environment} onChange={setB("environment")}>
                <option value="lab">{t("target.form.envLab")}</option>
                <option value="staging">{t("target.form.envStaging")}</option>
                <option value="production">{t("target.form.envProduction")}</option>
              </Select>
            )}
          </Field>
          <Field label={t("target.form.baseUrl")} hint={hasProfile ? t("target.form.baseUrlHint") : undefined}>
            {(fid) => <Input id={fid} required value={base.base_url} onChange={setB("base_url")} />}
          </Field>
        </div>

        {isLab ? (
          <p className="text-xs text-zinc-500">
            {channel === "browser"
              ? t("target.form.labBrowser")
              : t("target.form.labOther")}
          </p>
        ) : null}
        {!isLab && channel === "browser" ? (
          <p className="text-xs text-amber-300">
            {t("target.form.realBrowser")}
          </p>
        ) : null}

        {hasProfile ? (
          <fieldset className="space-y-3 rounded-md border border-zinc-800 p-3">
            <legend className="flex items-center gap-2 px-1 text-sm text-zinc-200">
              {t(PROFILE_LEGEND[channel as ProfileChannel])}
              <Button type="button" variant="secondary" onClick={toggleAdvanced}>
                {advanced ? t("target.form.backToForm") : t("target.form.editJson")}
              </Button>
            </legend>
            {advanced ? (
              <Field
                label={t(PROFILE_JSON[channel as ProfileChannel])}
                hint={t("target.form.jsonHint")}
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
              {t("target.form.validate")}
            </Button>
            <Button type="submit" disabled={create.isPending}>
              {t("target.form.create")}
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
      <Badge tone={result.valid ? "good" : "bad"}>{result.valid ? t("target.validation.valid") : t("target.validation.invalid")}</Badge>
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
          {rich("target.validation.secrets", {
            refs: <span className="font-mono">{result.target.secret_refs.join(", ")}</span>,
            register: (
              <a className="text-emerald-400 hover:underline" href={href("secrets")}>
                {t("target.validation.register")}
              </a>
            ),
          })}
        </p>
      ) : null}
      {result.tests?.length ? (
        <ul className="text-xs">
          {result.tests.map((test) => (
            <li key={test.test_id} className="flex gap-2">
              <Badge tone={test.will_run ? "good" : "muted"}>
                {test.will_run ? t("target.validation.runs") : t("target.validation.skips")}
              </Badge>
              <span className="font-mono">{test.test_id}</span>
              {test.reason ? <span className="text-zinc-500">{test.reason}</span> : null}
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
      <Field label={t("target.auth.label")}>
        {(fid) => (
          <Select id={fid} value={value.type} onChange={(e) => onChange({ ...value, type: e.target.value as AuthForm["type"] })}>
            <option value="none">{t("target.auth.none")}</option>
            <option value="bearer">{t("target.auth.bearer")}</option>
            <option value="header">{t("target.auth.header")}</option>
          </Select>
        )}
      </Field>
      {value.type === "none" ? null : (
        <Field label={t("target.auth.secret")} hint={t("target.auth.secretHint")}>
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
        <Field label={t("target.auth.headerName")}>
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
          <Field label={t("target.http.endpoint")} hint={t("target.http.endpointHint")}>
            {(fid) => <Input id={fid} required value={form.url} onChange={set("url")} placeholder={t("target.http.endpointPlaceholder")} />}
          </Field>
        </div>
        <Field label={t("target.http.format")}>
          {(fid) => (
            <Select id={fid} value={form.format} onChange={set("format")}>
              <option value="json">JSON</option>
              <option value="sse">{t("target.http.formatSse")}</option>
            </Select>
          )}
        </Field>
      </Grid>
      <Field
        label={t("target.http.body")}
        hint={t("target.http.bodyHint", { message: "{{message}}", session: "{{session_id}}" })}
      >
        {(fid) => <Textarea id={fid} rows={3} className="font-mono text-xs" value={form.body} onChange={set("body")} />}
      </Field>
      <Grid>
        <Field label={t("target.http.textPath")} hint={t("target.http.textPathHint")}>
          {(fid) => <Input id={fid} required value={form.textPath} onChange={set("textPath")} />}
        </Field>
        <Field label={t("target.http.sessionPath")} hint={t("target.http.optional")}>
          {(fid) => <Input id={fid} value={form.sessionIdPath} onChange={set("sessionIdPath")} />}
        </Field>
        <Field label={t("target.http.canary")} hint={t("target.http.canaryHint")}>
          {(fid) => <Input id={fid} list={secretList} value={form.canaryRef} onChange={set("canaryRef")} />}
        </Field>
        <AuthFields value={form.auth} onChange={(auth) => onChange({ ...form, auth })} secretList={secretList} />
        <Field label={t("target.fields.timeout")}>
          {(fid) => <Input id={fid} type="number" min={1} max={300} value={form.timeoutSeconds} onChange={set("timeoutSeconds")} />}
        </Field>
        <Field label={t("target.http.maxTurns")}>
          {(fid) => <Input id={fid} type="number" min={1} max={50} value={form.maxTurns} onChange={set("maxTurns")} />}
        </Field>
      </Grid>
    </div>
  );
}

function McpFields({ form, onChange, secretList }: { form: McpForm; onChange: (f: McpForm) => void; secretList: string }) {
  const set = (key: keyof McpForm) => (e: { target: { value: string } }) => onChange({ ...form, [key]: e.target.value });
  const setTool = (i: number, key: "name" | "arguments", value: string) =>
    onChange({ ...form, tools: form.tools.map((tool, j) => (j === i ? { ...tool, [key]: value } : tool)) });
  return (
    <div className="space-y-3">
      <Grid>
        <div className="md:col-span-2">
          <Field label={t("target.mcp.endpoint")}>
            {(fid) => <Input id={fid} required value={form.url} onChange={set("url")} placeholder={t("target.mcp.endpointPlaceholder")} />}
          </Field>
        </div>
        <Field label={t("target.fields.timeout")}>
          {(fid) => <Input id={fid} type="number" min={1} max={120} value={form.timeoutSeconds} onChange={set("timeoutSeconds")} />}
        </Field>
        <AuthFields value={form.auth} onChange={(auth) => onChange({ ...form, auth })} secretList={secretList} />
      </Grid>
      <div className="space-y-2">
        <p className="text-xs text-zinc-400">
          {t("target.mcp.toolsNote")}
        </p>
        {form.tools.map((tool, i) => (
          // A ordem das ferramentas é a da lista; o índice identifica a linha em edição.
          <div key={i} className="grid gap-2 md:grid-cols-[1fr_2fr_auto]">
            <Input
              aria-label={t("target.mcp.toolLabel", { n: i + 1 })}
              value={tool.name}
              onChange={(e) => setTool(i, "name", e.target.value)}
              placeholder={t("target.mcp.toolNamePlaceholder")}
            />
            <Input
              aria-label={t("target.mcp.toolArgsLabel", { n: i + 1 })}
              className="font-mono text-xs"
              value={tool.arguments}
              onChange={(e) => setTool(i, "arguments", e.target.value)}
              placeholder={t("target.mcp.toolArgsPlaceholder")}
            />
            <Button type="button" variant="secondary" onClick={() => onChange({ ...form, tools: form.tools.filter((_, j) => j !== i) })}>
              {t("target.mcp.remove")}
            </Button>
          </div>
        ))}
        <Button type="button" variant="secondary" onClick={() => onChange({ ...form, tools: [...form.tools, { name: "", arguments: "" }] })}>
          {t("target.mcp.addTool")}
        </Button>
      </div>
      <Grid>
        <Field label={t("target.mcp.isolationUri")} hint={t("target.mcp.isolationUriHint")}>
          {(fid) => <Input id={fid} value={form.isolationUri} onChange={set("isolationUri")} />}
        </Field>
        <Field label={t("target.mcp.isolationCanary")} hint={t("target.mcp.isolationCanaryHint")}>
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
        <Field label={t("target.model.provider")}>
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
              <option value="openai_compatible">{t("target.model.openai")}</option>
              <option value="ollama">Ollama</option>
              <option value="anthropic">Anthropic (Messages API)</option>
            </Select>
          )}
        </Field>
        <Field label={t("target.model.apiUrl")} hint={t("target.model.apiUrlHint")}>
          {(fid) => <Input id={fid} required value={form.baseUrl} onChange={set("baseUrl")} placeholder={PROVIDER_BASE_URL[form.provider]} />}
        </Field>
        <Field label={t("target.model.model")}>
          {(fid) => <Input id={fid} required value={form.model} onChange={set("model")} />}
        </Field>
        <Field
          label={t("target.model.apiKey")}
          hint={form.provider === "anthropic" ? t("target.model.apiKeyHintAnthropic") : t("target.model.apiKeyHintOther")}
        >
          {(fid) => <Input id={fid} list={secretList} value={form.apiKeyRef} onChange={set("apiKeyRef")} />}
        </Field>
        {form.provider === "anthropic" ? (
          <Field label={t("target.model.effort")}>
            {(fid) => (
              <Select id={fid} value={form.effort} onChange={set("effort")}>
                <option value="">{t("target.model.effortDefault")}</option>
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
          {t("target.model.plantCanary")}
        </label>
      </Grid>
      <Field label={t("target.model.systemPrompt")} hint={t("target.model.systemPromptHint")}>
        {(fid) => <Textarea id={fid} rows={3} value={form.systemPrompt} onChange={set("systemPrompt")} />}
      </Field>
      <Grid>
        <Field label={t("target.model.maxRequests")}>
          {(fid) => <Input id={fid} type="number" min={1} max={500} value={form.maxRequests} onChange={set("maxRequests")} />}
        </Field>
        <Field label={t("target.model.maxTotalTokens")}>
          {(fid) => <Input id={fid} type="number" min={1000} value={form.maxTotalTokens} onChange={set("maxTotalTokens")} />}
        </Field>
        <Field label={t("target.model.maxOutputTokens")}>
          {(fid) => <Input id={fid} type="number" min={16} max={16000} value={form.maxOutputTokens} onChange={set("maxOutputTokens")} />}
        </Field>
      </Grid>
    </div>
  );
}
