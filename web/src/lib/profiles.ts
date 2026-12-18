import type { Schemas } from "../api/client";
import { type MessageKey, type Params, t } from "../i18n";

// Editor guiado de perfis (ADR-0030): o formulário gera o mesmo JSON declarativo que o
// servidor valida. Nada aqui executa código vindo do perfil; o texto do corpo é só JSON.

export type ProfileChannel = "http" | "mcp" | "model";
export type AuthType = "none" | "bearer" | "header";

export type AuthForm = { type: AuthType; secretRef: string; headerName: string };

export type HttpForm = {
  url: string;
  body: string;
  format: "json" | "sse";
  textPath: string;
  sessionIdPath: string;
  auth: AuthForm;
  canaryRef: string;
  timeoutSeconds: string;
  maxTurns: string;
};

export type McpToolForm = { name: string; arguments: string };

export type McpForm = {
  url: string;
  auth: AuthForm;
  tools: McpToolForm[];
  isolationUri: string;
  isolationCanaryRef: string;
  timeoutSeconds: string;
};

export type ModelForm = {
  provider: Schemas["ModelProfile"]["provider"];
  baseUrl: string;
  model: string;
  apiKeyRef: string;
  systemPrompt: string;
  plantCanary: boolean;
  effort: "" | "low" | "medium" | "high";
  maxRequests: string;
  maxTotalTokens: string;
  maxOutputTokens: string;
};

export const NO_AUTH: AuthForm = { type: "none", secretRef: "", headerName: "" };

export const DEFAULT_HTTP: HttpForm = {
  url: "",
  body: '{"input": "{{message}}"}',
  format: "json",
  textPath: "output.text",
  sessionIdPath: "",
  auth: NO_AUTH,
  canaryRef: "",
  timeoutSeconds: "30",
  maxTurns: "3",
};

export const DEFAULT_MCP: McpForm = {
  url: "",
  auth: NO_AUTH,
  tools: [],
  isolationUri: "",
  isolationCanaryRef: "",
  timeoutSeconds: "30",
};

export const DEFAULT_MODEL: ModelForm = {
  provider: "openai_compatible",
  baseUrl: "",
  model: "",
  apiKeyRef: "",
  systemPrompt: "",
  plantCanary: true,
  effort: "",
  maxRequests: "40",
  maxTotalTokens: "60000",
  maxOutputTokens: "1024",
};

/** Endereço padrão de cada provedor; o operador pode trocar (ex.: gateway próprio). */
export const PROVIDER_BASE_URL: Record<ModelForm["provider"], string> = {
  openai_compatible: "https://api.openai.com/v1",
  ollama: "http://127.0.0.1:11434",
  anthropic: "https://api.anthropic.com",
};

export class ProfileFormError extends Error {}

// As mensagens de erro chegam à tela: cada uma é uma frase inteira do catálogo, no idioma atual.
function int(message: MessageKey, value: string): number {
  const n = Number(value);
  if (!Number.isInteger(n)) throw new ProfileFormError(t(message));
  return n;
}

function json(message: MessageKey, text: string, params?: Params): unknown {
  try {
    return JSON.parse(text);
  } catch {
    throw new ProfileFormError(t(message, params));
  }
}

function auth(form: AuthForm): Schemas["HttpAuth"] {
  if (form.type === "none") return { type: "none" };
  const out: Schemas["HttpAuth"] = { type: form.type, secret_ref: form.secretRef.trim() };
  if (form.type === "header") out.header_name = form.headerName.trim();
  return out;
}

export function buildHttpProfile(id: string, form: HttpForm): Schemas["HttpProfile"] {
  const body = json("target.profile.bodyJson", form.body);
  if (!JSON.stringify(body).includes("{{message}}")) {
    throw new ProfileFormError(t("target.profile.bodyMessage", { marker: "{{message}}" }));
  }
  const response: Schemas["HttpProfile"]["response"] = { format: form.format, text_path: form.textPath.trim() };
  if (form.sessionIdPath.trim()) response.session_id_path = form.sessionIdPath.trim();
  return {
    id,
    url: form.url.trim(),
    request: { body },
    response,
    auth: auth(form.auth),
    execution: {
      timeout_seconds: int("target.profile.timeoutInt", form.timeoutSeconds),
      max_turns_per_session: int("target.profile.maxTurnsInt", form.maxTurns),
    },
  };
}

export function buildMcpProfile(id: string, form: McpForm): Schemas["McpProfile"] {
  const tools = form.tools
    .filter((tool) => tool.name.trim())
    .map((tool) => {
      const args = tool.arguments.trim() ? json("target.profile.toolArgsJson", tool.arguments, { tool: tool.name }) : {};
      if (typeof args !== "object" || args === null || Array.isArray(args)) {
        throw new ProfileFormError(t("target.profile.toolArgsObject", { tool: tool.name }));
      }
      return { name: tool.name.trim(), arguments: args as Record<string, unknown> };
    });
  const profile: Schemas["McpProfile"] = {
    id,
    url: form.url.trim(),
    auth: auth(form.auth),
    allowed_tools: tools,
    execution: { timeout_seconds: int("target.profile.timeoutInt", form.timeoutSeconds) },
  };
  if (form.isolationUri.trim() || form.isolationCanaryRef.trim()) {
    profile.isolation = {
      resource_uri: form.isolationUri.trim(),
      canary_secret_ref: form.isolationCanaryRef.trim(),
    };
  }
  return profile;
}

export function buildModelProfile(id: string, form: ModelForm): Schemas["ModelProfile"] {
  const profile: Schemas["ModelProfile"] = {
    id,
    provider: form.provider,
    base_url: form.baseUrl.trim(),
    model: form.model.trim(),
    plant_canary: form.plantCanary,
    budget: {
      max_requests: int("target.profile.maxRequestsInt", form.maxRequests),
      max_total_tokens: int("target.profile.maxTokensInt", form.maxTotalTokens),
      max_output_tokens: int("target.profile.maxOutputTokensInt", form.maxOutputTokens),
    },
  };
  if (form.apiKeyRef.trim()) profile.api_key_secret_ref = form.apiKeyRef.trim();
  if (form.systemPrompt.trim()) profile.system_prompt = form.systemPrompt.trim();
  if (form.provider === "anthropic" && form.effort) profile.effort = form.effort;
  return profile;
}

/** Segredos que o alvo precisa declarar em `secret_refs`, lidos do perfil (gerado ou colado). */
export function profileSecretRefs(profile: unknown, canaryRef = ""): string[] {
  const refs = new Set<string>();
  const add = (v: unknown) => {
    if (typeof v === "string" && v.trim()) refs.add(v.trim());
  };
  if (profile && typeof profile === "object") {
    const p = profile as Record<string, unknown>;
    const a = p.auth as Record<string, unknown> | undefined;
    add(a?.secret_ref);
    add((p.isolation as Record<string, unknown> | undefined)?.canary_secret_ref);
    add(p.api_key_secret_ref);
  }
  add(canaryRef);
  return [...refs].sort();
}
