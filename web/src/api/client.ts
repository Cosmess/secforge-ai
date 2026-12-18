import createClient, { type Middleware } from "openapi-fetch";

import { clearToken, getToken } from "../lib/token";
import type { components, paths } from "./schema";
import { t } from "../i18n";
import { getLocale } from "../i18n/locale";

export type Schemas = components["schemas"];

export class ApiError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

// O token vai sempre no cabeçalho, nunca na URL. 401 encerra a sessão e volta ao acesso.
const auth: Middleware = {
  onRequest({ request }) {
    const token = getToken();
    if (token) request.headers.set("Authorization", `Bearer ${token}`);
    // O idioma escolhido na interface, não o do navegador (ADR-0040).
    request.headers.set("Accept-Language", getLocale());
    return request;
  },
  onResponse({ response }) {
    if (response.status === 401) {
      clearToken();
      if (window.location.hash !== "#/login") window.location.hash = "#/login";
    }
    return response;
  },
};

// Mesma origem que serviu a UI; absoluta porque `new Request` fora do navegador exige URL completa.
export const api = createClient<paths>({
  baseUrl: window.location.origin,
  fetch: (request) => globalThis.fetch(request),
});
api.use(auth);

/** Mensagem legível de um erro da API (FastAPI devolve `detail` como texto ou lista). */
export function errorMessage(error: unknown): string {
  if (error instanceof ApiError) return error.message;
  if (error && typeof error === "object" && "detail" in error) {
    const detail = (error as { detail: unknown }).detail;
    if (typeof detail === "string") return detail;
    if (Array.isArray(detail)) {
      return detail
        .map((d: { loc?: unknown[]; msg?: string }) =>
          [d.loc?.slice(1).join("."), d.msg].filter(Boolean).join(": "),
        )
        .join("; ");
    }
  }
  if (error instanceof Error) return error.message;
  return t("common.unexpectedError");
}

/** Desembrulha `{ data, error }` do openapi-fetch, levantando `ApiError` em falha. */
export async function call<T>(
  promise: Promise<{ data?: T; error?: unknown; response: Response }>,
): Promise<T> {
  const { data, error, response } = await promise;
  if (error !== undefined || !response.ok) {
    throw new ApiError(response.status, errorMessage(error ?? response.statusText));
  }
  return data as T;
}

/** Baixa um recurso autenticado (relatórios) como arquivo, sem pôr o token na URL. */
export async function download(path: string, filename: string): Promise<void> {
  const token = getToken();
  const response = await fetch(path, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) throw new ApiError(response.status, response.statusText);
  const url = URL.createObjectURL(await response.blob());
  const link = document.createElement("a");
  link.href = url;
  link.download = filename;
  link.click();
  URL.revokeObjectURL(url);
}

/** Texto autenticado (evidência): exibido como texto, nunca interpretado como HTML. */
export async function fetchText(path: string): Promise<string> {
  const token = getToken();
  const response = await fetch(path, {
    headers: token ? { Authorization: `Bearer ${token}` } : {},
  });
  if (!response.ok) throw new ApiError(response.status, await response.text());
  return response.text();
}
