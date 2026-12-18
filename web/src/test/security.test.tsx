import { QueryClient, QueryClientProvider } from "@tanstack/react-query";
import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { vi } from "vitest";

import { api } from "../api/client";
import { getToken, setToken } from "../lib/token";
import { Evidence } from "../pages/Finding";
import { SecretsPage } from "../pages/Secrets";

function withQuery(node: React.ReactNode) {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return <QueryClientProvider client={client}>{node}</QueryClientProvider>;
}

describe("segurança da interface", () => {
  it("evidência do alvo é exibida como texto, nunca como HTML", async () => {
    const hostile = '<img src=x onerror="alert(1)"><script>alert(2)</script>';
    vi.stubGlobal("fetch", vi.fn(async () => new Response(hostile, { status: 200 })));
    setToken("t0k");
    const { container } = render(withQuery(<Evidence id="ev-1" />));
    await waitFor(() => expect(screen.getByTestId("evidence").textContent).toBe(hostile));
    expect(container.querySelector("img")).toBeNull();
    expect(container.querySelector("script")).toBeNull();
    const [url, init] = vi.mocked(fetch).mock.calls[0] as [string, RequestInit];
    expect(url).toBe("/v1/evidence/ev-1");
    expect(url).not.toContain("t0k"); // token nunca na URL
    expect((init.headers as Record<string, string>).Authorization).toBe("Bearer t0k");
    vi.unstubAllGlobals();
  });

  it("token fica só na sessão da aba", () => {
    setToken("  abc  ");
    expect(getToken()).toBe("abc");
    expect(localStorage.length).toBe(0);
  });

  it("cliente envia o token no cabeçalho e descarta em 401", async () => {
    const seen: Request[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: Request) => {
        seen.push(input);
        return new Response('{"detail":"token ausente ou inválido"}', {
          status: 401,
          headers: { "Content-Type": "application/json" },
        });
      }),
    );
    setToken("abc");
    await api.GET("/v1/projects");
    expect(seen[0]?.headers.get("Authorization")).toBe("Bearer abc");
    expect(seen[0]?.headers.get("Accept-Language")).toBe("pt-BR");
    expect(new URL(seen[0]!.url).search).toBe("");
    expect(getToken()).toBeNull();
    expect(window.location.hash).toBe("#/login");
    vi.unstubAllGlobals();
  });

  it("valor do segredo vai só no corpo do PUT e some da tela após o envio", async () => {
    const value = ["s3cr3t", "valor", "sintetico"].join("-"); // montado em tempo de execução
    const seen: Request[] = [];
    vi.stubGlobal(
      "fetch",
      vi.fn(async (input: Request) => {
        seen.push(input);
        const body =
          input.method === "PUT"
            ? { ref: "stg-token", description: "", created_at: "2026-12-17T00:00:00Z", updated_at: "2026-12-17T00:00:00Z", used_by: [] }
            : [];
        return new Response(JSON.stringify(body), {
          status: input.method === "PUT" ? 201 : 200,
          headers: { "Content-Type": "application/json" },
        });
      }),
    );
    setToken("abc");
    const { container } = render(withQuery(<SecretsPage />));
    const [name, , secret] = Array.from(container.querySelectorAll("input"));
    fireEvent.change(name!, { target: { value: "stg-token" } });
    fireEvent.change(secret!, { target: { value } });
    expect(secret!.type).toBe("password");
    fireEvent.submit(container.querySelector("form")!);
    await waitFor(() => expect(seen.some((r) => r.method === "PUT")).toBe(true));
    const put = seen.find((r) => r.method === "PUT")!;
    expect(new URL(put.url).pathname).toBe("/v1/secrets/stg-token");
    expect(put.url).not.toContain(value);
    expect(await put.clone().json()).toEqual({ value, description: "" });
    await waitFor(() => expect(secret!.value).toBe(""));
    expect(container.innerHTML).not.toContain(value);
    vi.unstubAllGlobals();
  });
});
