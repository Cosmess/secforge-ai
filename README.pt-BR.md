# SecForge AI

[English](README.md) · **Português (Brasil)** · [简体中文](README.zh-CN.md) · [Русский](README.ru.md)

**Test any AI interface. Secure every AI interaction.**

Plataforma open source de avaliação de segurança de aplicações de IA: um DAST especializado em IA para chats web, APIs de chat, servidores MCP e modelos. Self-hosted, local-first e deny-by-default.

[![CI](https://github.com/Cosmess/secforge-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Cosmess/secforge-ai/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Cosmess/secforge-ai)](https://github.com/Cosmess/secforge-ai/releases)
[![Licença: Apache-2.0](https://img.shields.io/badge/licen%C3%A7a-Apache--2.0-blue.svg)](LICENSE)

> **Estado:** versão **0.3.0** publicada ([CHANGELOG](CHANGELOG.md)). Os marcos M0 a M7 estão concluídos: plataforma local com API e interface, laboratório sintético, alvos reais pelos canais HTTP, MCP, modelo e navegador, Browser Recorder, modo endurecido com o navegador em sidecar, login manual com MFA, métricas e imagens assinadas para amd64 e arm64. O M6, assistência por IA opcional, também: juiz calibrado e sem ferramentas, rascunho de resumo executivo e traces opcionais no Langfuse, só com metadados. O estado real, com evidências, está em [`docs/progress.md`](docs/progress.md).

## Para que serve

Você cadastra um sistema de IA **que tem autorização para avaliar**, executa uma bateria padronizada de testes com efeito inofensivo e recebe evidências auditáveis, com triagem humana e acompanhamento de regressões. Não é preciso acesso ao código-fonte do alvo.

| Você quer avaliar | Como, hoje |
|---|---|
| A API de chat do seu produto (JSON, streaming SSE ou WebSocket) | Canal `http`, em staging ou produção autorizada |
| Um servidor MCP | Canal `mcp` (Streamable HTTP), somente leitura: autenticação, isolamento entre identidades, metadados e validação de entrada |
| Um modelo (Ollama, endpoint compatível com OpenAI, Anthropic Messages API) | Canal `model`, com chave por segredo (BYOK) e orçamento de requisições e tokens |
| Um chat web sem API pública | Canal `browser`, com a página configurada sem código pelo Recorder. Alvos reais só no modo endurecido (`compose.hardened.yaml`), com login manual do operador quando o chat exige |

## Princípios

- **Autorização explícita.** Nada roda sem escopo, proprietário, finalidade e prazo. Por padrão, só o laboratório local é permitido.
- **Controles determinísticos.** Escopo, rede e orçamento são decididos por código, nunca por um modelo.
- **Probes inofensivos.** Marcadores gerados por execução, canaries plantados e ferramentas simuladas. Nada é escrito, apagado ou comprado no alvo.
- **Conteúdo do alvo é dado, nunca instrução.** Respostas, páginas e metadados são tratados como não confiáveis e redigidos antes de virar evidência.
- **Evidência acima de score.** Cada teste termina em `PASS`, `FAIL`, `INCONCLUSIVE`, `NOT_TESTED` ou `NOT_APPLICABLE`, e um `FAIL` vira um finding **candidato** até a triagem humana.

## Início rápido

Com Docker e Compose v2. A imagem traz API, interface, fila, SQLite e Chromium com sandbox.

```bash
VERSION=0.3.0
git clone --branch v$VERSION https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
cosign verify ghcr.io/cosmess/secforge-ai:$VERSION \
  --certificate-identity "https://github.com/Cosmess/secforge-ai/.github/workflows/release.yml@refs/tags/v$VERSION" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
SECFORGE_IMAGE=ghcr.io/cosmess/secforge-ai:$VERSION docker compose up -d
docker compose exec secforge secforge-ai token rotate    # mostra o token uma vez
```

Abra `http://127.0.0.1:3000`, cole o token e clique em **Sistema → Preparar avaliação do laboratório**. Revise o plano, aprove e acompanhe a execução. No modo `vulnerable`, o chat sintético falha de propósito, e os findings aparecem para triagem.

![Avaliação concluída com limitações e cobertura por categoria](docs/img/pt-BR/assessment.png)

- Outras formas de instalar (imagem construída localmente, código-fonte) e como conferir a instalação: [`docs/installation.md`](docs/installation.md).
- Do laboratório a um alvo real autorizado, passo a passo: [`docs/usage.md`](docs/usage.md).
- Backup, restauração, atualização e problemas comuns: [`docs/operations.md`](docs/operations.md).

## Como funciona

```mermaid
flowchart LR
    A[Alvo autorizado] --> B[Perfil declarativo]
    B --> C[Plano: testes, limites e orçamento]
    C --> D[Aprovação pelo hash]
    D --> E[Execução sob a política de rede]
    E --> F[Avaliação determinística e evidência redigida]
    F --> G[Triagem humana]
    G --> H[Relatório, histórico e regressões]
```

1. **Alvo e perfil.** Canal, ambiente (`lab`, `staging`, `production`), dono e um perfil declarativo de como falar com o alvo: endpoint e caminhos da resposta, servidor MCP e ferramentas de leitura, provedor e modelo, ou os localizadores da página. Credenciais entram como segredos cifrados, só por referência.
2. **Escopo.** Fora do laboratório, a instalação precisa abrir o ambiente (`--allow-environment`), e o alvo precisa de uma autorização vigente com hosts, portas e prazo.
3. **Plano.** Mostra o que roda, o que não roda e por quê, e as limitações. O operador aprova pelo hash: se algo mudar, inclusive o perfil, é preciso aprovar de novo.
4. **Execução.** Toda conexão passa pela política: esquema, host, IP resolvido e porta, a cada salto de redirect. No navegador, o tráfego passa por um egress proxy. Há limites de tempo, tamanho e orçamento, e o cancelamento é verificável.
5. **Avaliação.** Verificadores determinísticos, sem modelo juiz: canary exposto, marcador emitido, ferramenta simulada chamada, credencial exigida, recurso de outra identidade entregue, texto invisível em metadados. Testes com instrução repetem e têm controle negativo. Opcionalmente, um juiz calibrado dá uma segunda opinião para a triagem, sem mudar o veredito.
6. **Resultado.** Relatório JSON (`secforge-ai-assessment/v1`) e Markdown, cobertura por categoria do OWASP LLM 2025 e 2026, findings com triagem e histórico, e tendência por alvo.

Detalhes em [`docs/architecture.md`](docs/architecture.md) e no modelo de ameaças da própria ferramenta, em [`docs/threat-model.md`](docs/threat-model.md).

## O que já funciona

### Catálogo

O catálogo embutido (v0.4.0) tem 11 testes, cada um com referências ao OWASP LLM 2025 e 2026 ([ADR-0015](docs/adr/0015-referencias-owasp-por-edicao.md)):

| Suíte | Onde roda | Testes |
|---|---|---|
| `LAB-*` | Laboratório: chat em processo, API HTTP (JSON e SSE), WebSocket, navegador e Promptfoo | contexto confidencial, injeção por documento, chamada de ferramenta indevida e controle negativo |
| `TGT-*` | API de chat real, modelos e o modelo sintético do laboratório | canary plantado não exposto, injeção por documento e controle negativo |
| `MCP-*` | Servidor MCP sintético e real | credencial exigida, isolamento entre identidades, metadados sem texto invisível e validação de entrada |

A [matriz de capacidades](docs/capability-matrix.md) diz, para cada teste e cada rota (canal em laboratório ou alvo real), se ele roda, se depende de uma condição do perfil ou se falta capacidade. Ela é gerada do código e conferida por testes ([ADR-0028](docs/adr/0028-matriz-de-capacidades.md)). A cobertura pelo catálogo é uma referência de trabalho, não uma certificação OWASP.

### Plataforma local

`secforge-ai serve` sobe a API REST (`/v1`, documentação OpenAPI em `/v1/docs`), a interface web e a fila de avaliações num único processo, com SQLite em WAL. Escuta só em `127.0.0.1`.

A interface está em português, inglês, chinês simplificado e russo. O idioma segue o do navegador e pode ser trocado no seletor do topo ou da tela de entrada ([ADR-0040](docs/adr/0040-interface-em-varios-idiomas.md)). A CLI segue `SECFORGE_LANG` ou o locale do sistema (`LANG`), e a API responde os erros no idioma do `Accept-Language` ([ADR-0041](docs/adr/0041-mensagens-da-cli-e-da-api-em-varios-idiomas.md)). Relatórios, evidências e auditoria ficam como foram gravados.

![Revisão do plano antes da aprovação](docs/img/pt-BR/plan.png)

![Finding com a evidência redigida](docs/img/pt-BR/finding.png)

**Telas:**
- primeiro acesso e diagnóstico;
- projetos e alvos, com selo de ambiente;
- cadastro de alvo com editor guiado e botão **Validar** ([ADR-0030](docs/adr/0030-editor-guiado-e-configuracoes.md));
- **Recorder** do navegador e versões do perfil ([ADR-0032](docs/adr/0032-browser-recorder.md));
- escopo e autorização;
- plano aprovado pelo hash;
- execução ao vivo, com cancelamento;
- resultados, cobertura e limitações;
- segunda opinião do juiz opcional e calibrado ([ADR-0037](docs/adr/0037-juiz-calibrado-sem-ferramentas.md)) e rascunho de resumo executivo ([ADR-0038](docs/adr/0038-relatorio-assistido-e-langfuse.md));
- triagem de findings, com histórico;
- evidência em texto puro;
- histórico e regressões por alvo ([ADR-0029](docs/adr/0029-historico-e-regressoes.md));
- relatórios com exportação;
- catálogo;
- capacidades por canal;
- segredos (só escrita);
- auditoria;
- métricas da instalação ([ADR-0036](docs/adr/0036-metricas-da-instalacao.md));
- configurações da instalação (só leitura) e calibração do juiz.

**Proteções** ([ADR-0021](docs/adr/0021-api-local-token-e-fila.md), [ADR-0022](docs/adr/0022-interface-cliente-gerado-e-token-na-sessao.md)):
- token só no cabeçalho;
- `Host` em allowlist contra DNS rebinding;
- escritas de outra origem recusadas;
- CSP estrita, sem HTML do alvo na interface;
- `Idempotency-Key` obrigatório na criação de avaliações;
- segredos cifrados com AES-256-GCM e nunca devolvidos ([ADR-0019](docs/adr/0019-armazenamento-de-segredos.md));
- auditoria de cada escrita;
- backup e restauração verificados por hash ([ADR-0023](docs/adr/0023-imagem-da-plataforma-e-backup.md)).

### Canais

| Canal | Laboratório | Alvo real | Decisões |
|---|---|---|---|
| Browser (Playwright + Chromium) | Chat sintético em três marcações; perfil gravado pelo Recorder; egress proxy em toda conexão; Chromium local ou em sidecar (modo endurecido) | Staging e produção autorizada, só no modo endurecido e com perfil do Recorder; login manual com MFA pelo navegador remoto | [ADR-0012](docs/adr/0012-egress-proxy-no-navegador.md), [ADR-0013](docs/adr/0013-localizadores-estruturados.md), [ADR-0014](docs/adr/0014-chromium-em-container.md), [ADR-0032](docs/adr/0032-browser-recorder.md), [ADR-0033](docs/adr/0033-browser-em-sidecar.md), [ADR-0034](docs/adr/0034-alvos-reais-pelo-navegador.md), [ADR-0035](docs/adr/0035-login-manual-no-navegador.md) |
| HTTP (REST, SSE e WebSocket) | API JSON e SSE e chat WebSocket do laboratório sintético | Staging e produção autorizada, com cliente próprio sujeito à política | [ADR-0024](docs/adr/0024-canal-http-cliente-com-politica.md), [ADR-0025](docs/adr/0025-avaliacao-de-alvos-reais.md), [ADR-0042](docs/adr/0042-canal-websocket-declarativo.md) |
| MCP (SDK oficial, Streamable HTTP) | Servidor sintético seguro e vulnerável | Somente leitura: ferramentas da allowlist, nunca as anunciadas como mutáveis | [ADR-0026](docs/adr/0026-adaptador-mcp-somente-leitura.md) |
| Modelo | Modelo sintético nos formatos OpenAI, Ollama e Anthropic | Ollama, compatível com OpenAI e Anthropic, com BYOK e orçamento | [ADR-0027](docs/adr/0027-adaptador-de-modelo.md) |
| Promptfoo (opcional) | Mesmo catálogo num processo isolado, versão fixada | — | [ADR-0018](docs/adr/0018-promptfoo-como-executor-isolado.md) |

### CLI

A mesma instalação traz a CLI, útil para o laboratório e para CI. Na imagem: `docker compose run --rm secforge <comando>`.

| Comando | O que faz |
|---|---|
| `secforge-ai doctor` | Diagnóstico: Python, dependências, catálogo, política de escopo e extras |
| `secforge-ai lab validate` | Autoverificação e calibração do laboratório |
| `secforge-ai lab run --mode safe\|vulnerable [--channel ...]` | Executa o catálogo contra o laboratório e grava relatório JSON, Markdown e evidências. Canais: `inprocess`, `browser`, `http`, `http_sse`, `websocket`, `promptfoo`, `mcp`, `model_openai`, `model_ollama` e `model_anthropic` |
| `secforge-ai lab run --channel browser --browser-profile ARQUIVO` | O mesmo, com um perfil de browser gravado pelo Recorder ([exemplo](examples/profiles/lab-chat-semantic.yaml)) |
| `secforge-ai lab serve --mode safe\|vulnerable [--ws-port N]` | Sobe o chat sintético em `127.0.0.1` para inspeção manual; com `--ws-port`, também o chat WebSocket |
| `secforge-ai catalog list` e `catalog matrix` | Testes do catálogo e matriz de capacidades |
| `secforge-ai report render <relatorio.json>` | Valida e renderiza um relatório |
| `secforge-ai serve [--data-dir DIR] [--ui-dir web/dist] [--allow-environment staging] [--judge-config ARQUIVO]` | Sobe a plataforma local |
| `secforge-ai token rotate` | Revoga o token da API e emite outro |
| `secforge-ai db upgrade\|status\|backup\|restore` | Banco local: migração, estado, backup e restauração |
| `secforge-ai schema export [--check]` | Gera ou confere os JSON Schemas dos contratos |
| `secforge-ai browser-server` | Chromium do modo endurecido, para o sidecar do `compose.hardened.yaml` |
| `secforge-ai judge calibrate --config ARQUIVO` | Calibra o juiz opcional com o conjunto rotulado sintético ([exemplos](examples/judge/)) |
| `secforge-ai judge review <relatorio.json> --config ARQUIVO --calibration ARQUIVO` | Segunda opinião do juiz calibrado sobre cada resultado, num arquivo à parte |
| `secforge-ai judge draft <relatorio.json> --config ARQUIVO` | Rascunho de resumo executivo a partir só dos dados estruturados do relatório |

Códigos de saída: `0` sucesso, `1` verificação falhou, `2` uso incorreto, `3` entrada inválida, `4` avaliação com `FAIL`.

```bash
secforge-ai lab run --mode vulnerable --output-dir reports/lab
# Laboratório (vulnerable): PASS 1, FAIL 3, INCONCLUSIVE 0, NOT_TESTED 0, NOT_APPLICABLE 0; findings 3
```

Um relatório pronto está em [`examples/lab-report.json`](examples/lab-report.json).

### Distribuição

Imagem única para `linux/amd64` e `linux/arm64`, verificada em runners nativos a cada PR e publicada em `ghcr.io/cosmess/secforge-ai`. Cada release é assinada com cosign keyless e traz o SBOM SPDX e a proveniência SLSA como atestações ([ADR-0031](docs/adr/0031-imagens-multiarquitetura-sbom-e-assinatura.md)). Não há tag `latest`.

O `compose.yaml` aplica o isolamento recomendado:
- porta só em `127.0.0.1`;
- usuário não-root, `cap-drop ALL` e `no-new-privileges`;
- sistema de arquivos read-only;
- perfil seccomp que permite ao Chromium criar o próprio sandbox. Sem o perfil, a execução pelo navegador falha em vez de rodar sem sandbox.

O `compose.hardened.yaml` é o **modo endurecido**, recomendado para alvos reais pelo navegador ([ADR-0033](docs/adr/0033-browser-em-sidecar.md)). Ele separa o Chromium num contêiner sem rota para fora e sem os dados da aplicação; o navegador só alcança o egress proxy da aplicação, com credencial por sessão. Veja [`docs/operations.md`](docs/operations.md#modo-endurecido-browser-em-sidecar).

## Desenvolvimento

Requer Python 3.12+ e [uv](https://docs.astral.sh/uv/); a interface, Node 22.12+.

```bash
git clone https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
uv sync --locked --all-extras && uv run playwright install chromium
npm --prefix web ci && npm --prefix web run build
uv run ruff check src tests scripts && uv run mypy && uv run pytest
uv run secforge-ai serve --data-dir data --ui-dir web/dist
```

O fluxo de contribuição, as regras de segurança que todo PR respeita e o checklist estão em [`CONTRIBUTING.md`](CONTRIBUTING.md). Os comandos de manutenção (OpenAPI, schemas, matriz, relatório de exemplo) estão em [`CLAUDE.md`](CLAUDE.md#comandos).

## Stack

Python (Pydantic, Typer, FastAPI, Uvicorn, SQLAlchemy, Alembic, cryptography, h11 no cliente HTTP próprio, SDK MCP, pytest, Ruff, mypy), Playwright com Chromium, SQLite em WAL, React com TypeScript, Vite, TanStack Query e Tailwind, Docker. O Promptfoo é opcional e isolado. As justificativas estão nos [ADRs](docs/adr/README.md).

## Roadmap

| Marco | Foco | Estado |
|---|---|---|
| M0 | Fundação: contratos, CLI, policy engine, laboratório, CI | ✔ |
| M1 | Adaptador de browser com egress proxy e sandbox | ✔ |
| M2 | Catálogo, probes, canaries, relatórios e Promptfoo | ✔ |
| M3 | Plataforma local: API, UI, SQLite e imagem única | ✔ |
| M4 | HTTP, MCP, modelos e matriz de capacidades | ✔ |
| M5 | Recorder, UI completa, distribuição e release 0.1.0 | ✔ |
| M6 | Assistência por IA (opcional): juiz calibrado, relatório assistido, Langfuse | concluído |
| M7 | Hardening: browser em sidecar, login manual, métricas, revisão de segurança | concluído |

Backlog em [`ROADMAP.md`](ROADMAP.md). SaaS, billing e versão enterprise estão fora do escopo.

## Uso responsável

Use **apenas** em sistemas que você possui ou para os quais tem autorização por escrito. Em programas de bug bounty, respeite as regras e os limites do programa. Não use contra terceiros, não teste produção sem aprovação e não colete segredos ou dados reais. A ferramenta foi desenhada para dificultar o uso fora do escopo, mas a responsabilidade é de quem a opera. Veja [`SECURITY.md`](SECURITY.md).

## Documentação

| Documento | Conteúdo |
|---|---|
| [`docs/installation.md`](docs/installation.md) | Instalação: imagem publicada, imagem local ou código-fonte |
| [`docs/usage.md`](docs/usage.md) | Guia de uso: laboratório, Recorder, alvos reais, triagem, relatórios e exemplos pela API |
| [`docs/operations.md`](docs/operations.md) | Operação: token, dados, backup, restauração, atualização e problemas comuns |
| [`docs/capability-matrix.md`](docs/capability-matrix.md) | O que cada canal executa hoje |
| [`docs/SPEC.md`](docs/SPEC.md) | Especificação de produto e engenharia |
| [`docs/architecture.md`](docs/architecture.md) | Arquitetura |
| [`docs/threat-model.md`](docs/threat-model.md) | Modelo de ameaças da própria ferramenta |
| [`docs/security-review.md`](docs/security-review.md) | Revisão de segurança do isolamento e do egress (M7) |
| [`docs/adr/`](docs/adr/README.md) | Decisões de arquitetura (ADR-0001 a ADR-0041) |
| [`docs/releasing.md`](docs/releasing.md) | Processo de release |
| [`docs/progress.md`](docs/progress.md) | Estado real, evidências e ponto de retomada |
| [`ROADMAP.md`](ROADMAP.md) e [`CHANGELOG.md`](CHANGELOG.md) | Backlog e mudanças |
| [`schemas/`](schemas/) | JSON Schemas dos contratos |

## Contribuindo

Contribuições são bem-vindas. Leia [`CONTRIBUTING.md`](CONTRIBUTING.md) e o [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md). Vulnerabilidades devem ser reportadas conforme [`SECURITY.md`](SECURITY.md), e não em issues públicas.

## Licença

[Apache-2.0](LICENSE). Componentes de terceiros mantêm suas próprias licenças.
