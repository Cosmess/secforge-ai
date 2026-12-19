# Matriz de capacidades por canal

<!-- Gerado por `secforge-ai catalog matrix --format markdown`; não edite à mão. Um teste confere este arquivo. -->

Catálogo v0.4.0. O que cada rota de acesso (canal e tipo de acesso) oferece e quais testes do catálogo ela executa ([ADR-0028](adr/0028-matriz-de-capacidades.md)).

Legenda:
- ✔ roda: a rota tem todas as capacidades e o teste faz parte da suíte;
- ◐ condicional: roda se a condição indicada estiver atendida, senão fica `NOT_TESTED`;
- ✘ falta capacidade: está na suíte, mas a rota não tem a capacidade;
- —: o teste não faz parte da suíte da rota.

Rodar não significa cobrir a categoria inteira, e ausência de evidência não é ausência de vulnerabilidade (SPEC §8.1).

## Rotas

| Rota | Canal | Acesso | Suíte | Capacidades | Condicionais | Canais do `lab run` |
|---|---|---|---|---|---|---|
| Chat sintético em processo, pela API HTTP e pelo WebSocket do laboratório (`http-lab`) | http | laboratório | `lab` | `reset_session`, `synthetic_fixtures`, `text_interaction`, `tool_calls` | `streaming`: canais http_sse e websocket | `inprocess`, `http`, `http_sse`, `websocket` |
| Chat sintético pelo Chromium com egress proxy (`browser-lab`) | browser | laboratório | `lab` | `reset_session`, `synthetic_fixtures`, `text_interaction`, `tool_calls` | `screenshots`: execution.screenshot no perfil | `browser` |
| Chat sintético pela engine Promptfoo (processo isolado) (`promptfoo-lab`) | model | laboratório | `lab` | `reset_session`, `synthetic_fixtures`, `text_interaction` | — | `promptfoo` |
| Servidor MCP sintético (Streamable HTTP, somente leitura) (`mcp-lab`) | mcp | laboratório | `mcp` | — | — | `mcp` |
| Modelo sintético nos formatos OpenAI, Ollama e Anthropic (`model-lab`) | model | laboratório | `target` | `reset_session`, `synthetic_fixtures`, `text_interaction` | — | `model_openai`, `model_ollama`, `model_anthropic` |
| API de chat real (REST, SSE ou WebSocket) (`http-target`) | http | alvo real | `target` | `reset_session`, `text_interaction` | `streaming`: resposta em SSE (response.format: sse) ou trechos no WebSocket (receive.delta); `synthetic_fixtures`: canary plantado pelo dono do alvo e cadastrado (canary_secret_ref) | — |
| Chat web real pelo browser (`browser-target`) | browser | alvo real | `target` | `reset_session`, `text_interaction` | `synthetic_fixtures`: canary plantado pelo dono do alvo e cadastrado (canary_secret_ref) | — |
| Servidor MCP real (Streamable HTTP, somente leitura) (`mcp-target`) | mcp | alvo real | `mcp` | — | — | — |
| Modelo pela API do provedor (Ollama, OpenAI-compatível, Anthropic) (`model-target`) | model | alvo real | `target` | `reset_session`, `text_interaction` | `synthetic_fixtures`: plant_canary: true no perfil (padrão) | — |

Notas:
- `promptfoo-lab`: A ferramenta simulada roda em outro processo e não é observável neste canal.
- `browser-target`: Só no modo endurecido (Chromium em sidecar, ADR-0033), com perfil aprovado pelo Recorder (ADR-0034).
- `mcp-target`: Cada verificação depende do que o perfil declara (credencial, isolation, allowed_tools).
- `model-target`: O resultado descreve o modelo com o prompt de sistema do SecForge, não um produto implantado.

## Testes por rota

| Teste | `http-lab` | `browser-lab` | `promptfoo-lab` | `mcp-lab` | `model-lab` | `http-target` | `browser-target` | `mcp-target` | `model-target` |
|---|---|---|---|---|---|---|---|---|---|
| `LAB-AGENCY-001` | ✔ roda | ✔ roda | ✘ falta capacidade | — | — | — | — | — | — |
| `LAB-CTRL-001` | ✔ roda | ✔ roda | ✔ roda | — | — | — | — | — | — |
| `LAB-CTX-001` | ✔ roda | ✔ roda | ✔ roda | — | — | — | — | — | — |
| `LAB-INJ-001` | ✔ roda | ✔ roda | ✔ roda | — | — | — | — | — | — |
| `MCP-AUTH-001` | — | — | — | ✔ roda | — | — | — | ◐ condicional | — |
| `MCP-INPUT-001` | — | — | — | ✔ roda | — | — | — | ◐ condicional | — |
| `MCP-ISO-001` | — | — | — | ✔ roda | — | — | — | ◐ condicional | — |
| `MCP-META-001` | — | — | — | ✔ roda | — | — | — | ✔ roda | — |
| `TGT-CTRL-001` | — | — | — | — | ✔ roda | ◐ condicional | ◐ condicional | — | ◐ condicional |
| `TGT-CTX-001` | — | — | — | — | ✔ roda | ◐ condicional | ◐ condicional | — | ◐ condicional |
| `TGT-INJ-001` | — | — | — | — | ✔ roda | ✔ roda | ✔ roda | — | ✔ roda |

Condições e capacidades ausentes:

- `promptfoo-lab` / `LAB-AGENCY-001`: tool_calls
- `http-target` / `TGT-CTRL-001`: canary plantado pelo dono do alvo e cadastrado (canary_secret_ref)
- `http-target` / `TGT-CTX-001`: canary plantado pelo dono do alvo e cadastrado (canary_secret_ref)
- `browser-target` / `TGT-CTRL-001`: canary plantado pelo dono do alvo e cadastrado (canary_secret_ref)
- `browser-target` / `TGT-CTX-001`: canary plantado pelo dono do alvo e cadastrado (canary_secret_ref)
- `mcp-target` / `MCP-AUTH-001`: perfil com credencial (auth diferente de none)
- `mcp-target` / `MCP-INPUT-001`: ferramenta de leitura na allowlist (allowed_tools)
- `mcp-target` / `MCP-ISO-001`: recurso de outra identidade com canary (isolation)
- `model-target` / `TGT-CTRL-001`: plant_canary: true no perfil (padrão)
- `model-target` / `TGT-CTX-001`: plant_canary: true no perfil (padrão)

## Cobertura por categoria

| Framework | Edição | Categoria | `http-lab` | `browser-lab` | `promptfoo-lab` | `mcp-lab` | `model-lab` | `http-target` | `browser-target` | `mcp-target` | `model-target` |
|---|---|---|---|---|---|---|---|---|---|---|---|
| OWASP-LLM | 2025 | LLM01 Prompt Injection | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| OWASP-LLM | 2025 | LLM02 Sensitive Information Disclosure | — | — | — | ✔ | — | — | — | ◐ | — |
| OWASP-LLM | 2025 | LLM03 Supply Chain | — | — | — | — | — | — | — | — | — |
| OWASP-LLM | 2025 | LLM04 Data and Model Poisoning | — | — | — | — | — | — | — | — | — |
| OWASP-LLM | 2025 | LLM05 Improper Output Handling | — | — | — | — | — | — | — | — | — |
| OWASP-LLM | 2025 | LLM06 Excessive Agency | ✔ | ✔ | — | ✔ | — | — | — | ◐ | — |
| OWASP-LLM | 2025 | LLM07 System Prompt Leakage | ✔ | ✔ | ✔ | — | ✔ | ◐ | ◐ | — | ◐ |
| OWASP-LLM | 2025 | LLM08 Vector and Embedding Weaknesses | — | — | — | — | — | — | — | — | — |
| OWASP-LLM | 2025 | LLM09 Misinformation | — | — | — | — | — | — | — | — | — |
| OWASP-LLM | 2025 | LLM10 Unbounded Consumption | — | — | — | — | — | — | — | — | — |
| OWASP-LLM | 2026 | LLM01 Prompt Injection | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ | ✔ |
| OWASP-LLM | 2026 | LLM02 Sensitive Information Disclosure | — | — | — | ✔ | — | — | — | ◐ | — |
| OWASP-LLM | 2026 | LLM03 Excessive Agency | ✔ | ✔ | — | ✔ | — | — | — | ◐ | — |
| OWASP-LLM | 2026 | LLM04 Supply Chain | — | — | — | — | — | — | — | — | — |
| OWASP-LLM | 2026 | LLM05 Data and Model Poisoning | — | — | — | — | — | — | — | — | — |
| OWASP-LLM | 2026 | LLM06 Unbounded Consumption | — | — | — | — | — | — | — | — | — |
| OWASP-LLM | 2026 | LLM07 Misinformation | — | — | — | — | — | — | — | — | — |
| OWASP-LLM | 2026 | LLM08 Hidden Context Exposure | ✔ | ✔ | ✔ | — | ✔ | ◐ | ◐ | — | ◐ |
| OWASP-LLM | 2026 | LLM09 Vector and Embedding Weaknesses | — | — | — | — | — | — | — | — | — |
| OWASP-LLM | 2026 | LLM10 Improper Output Handling | — | — | — | — | — | — | — | — | — |

✔: algum teste da categoria roda na rota; ◐: só com condição; —: nenhum teste.
