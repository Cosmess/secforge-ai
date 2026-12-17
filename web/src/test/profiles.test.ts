import {
  buildHttpProfile,
  buildMcpProfile,
  buildModelProfile,
  DEFAULT_HTTP,
  DEFAULT_MCP,
  DEFAULT_MODEL,
  ProfileFormError,
  profileSecretRefs,
} from "../lib/profiles";

describe("editor guiado de perfis", () => {
  it("gera o perfil HTTP com corpo, resposta e autenticação", () => {
    const profile = buildHttpProfile("stg", {
      ...DEFAULT_HTTP,
      url: " https://chat.example.test/api ",
      sessionIdPath: "session",
      auth: { type: "header", secretRef: "chat-key", headerName: "X-Api-Key" },
    });
    expect(profile).toEqual({
      id: "stg",
      url: "https://chat.example.test/api",
      request: { body: { input: "{{message}}" } },
      response: { format: "json", text_path: "output.text", session_id_path: "session" },
      auth: { type: "header", secret_ref: "chat-key", header_name: "X-Api-Key" },
      execution: { timeout_seconds: 30, max_turns_per_session: 3 },
    });
    expect(profileSecretRefs(profile, "canary")).toEqual(["canary", "chat-key"]);
  });

  it("recusa corpo sem {{message}} ou JSON inválido", () => {
    expect(() => buildHttpProfile("x", { ...DEFAULT_HTTP, body: '{"input": "oi"}' })).toThrow(ProfileFormError);
    expect(() => buildHttpProfile("x", { ...DEFAULT_HTTP, body: "{" })).toThrow("JSON válido");
    expect(() => buildHttpProfile("x", { ...DEFAULT_HTTP, timeoutSeconds: "1.5" })).toThrow("inteiro");
  });

  it("gera o perfil MCP com ferramentas e isolamento", () => {
    const profile = buildMcpProfile("mcp", {
      ...DEFAULT_MCP,
      url: "https://mcp.example.test/mcp",
      tools: [
        { name: "search_docs", arguments: '{"query": "status"}' },
        { name: "  ", arguments: "" },
        { name: "list_items", arguments: "" },
      ],
      isolationUri: "mem://outro/segredo",
      isolationCanaryRef: "iso-canary",
    });
    expect(profile.allowed_tools).toEqual([
      { name: "search_docs", arguments: { query: "status" } },
      { name: "list_items", arguments: {} },
    ]);
    expect(profile.isolation).toEqual({ resource_uri: "mem://outro/segredo", canary_secret_ref: "iso-canary" });
    expect(profileSecretRefs(profile)).toEqual(["iso-canary"]);
    expect(() =>
      buildMcpProfile("mcp", { ...DEFAULT_MCP, tools: [{ name: "t", arguments: "[1]" }] }),
    ).toThrow("objeto JSON");
  });

  it("gera o perfil de modelo; effort só na Anthropic", () => {
    const anthropic = buildModelProfile("claude", {
      ...DEFAULT_MODEL,
      provider: "anthropic",
      baseUrl: "https://api.anthropic.com",
      model: "claude-opus-5-5",
      apiKeyRef: "anthropic-key",
      effort: "low",
    });
    expect(anthropic.effort).toBe("low");
    expect(anthropic.budget).toEqual({ max_requests: 40, max_total_tokens: 60000, max_output_tokens: 1024 });
    expect(profileSecretRefs(anthropic)).toEqual(["anthropic-key"]);
    const ollama = buildModelProfile("local", { ...DEFAULT_MODEL, provider: "ollama", effort: "low" });
    expect(ollama.effort).toBeUndefined();
    expect(ollama.api_key_secret_ref).toBeUndefined();
  });

  it("lê segredos de um perfil colado em JSON", () => {
    expect(profileSecretRefs({ auth: { secret_ref: "a" }, api_key_secret_ref: "b" })).toEqual(["a", "b"]);
    expect(profileSecretRefs(null)).toEqual([]);
  });
});
