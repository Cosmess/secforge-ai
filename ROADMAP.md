# Roadmap

Backlog por milestone. Os critérios de aceite estão em [`docs/SPEC.md` §19](docs/SPEC.md); o estado real e as evidências ficam em [`docs/progress.md`](docs/progress.md). Uma caixa só é marcada com evidência registrada.

Prioridade inicial: **M0, M1 e M2** (CLI, chat local e relatório) antes da UI completa. Não há prazos prometidos.

## M0 — Fundação

- [x] Pacote Python `secforge` com `pyproject.toml`, `uv.lock`, Ruff, mypy estrito e pytest
- [x] Contratos de domínio Pydantic versionados (`TargetDefinition`, `ScopeApproval`, `Capabilities`, `Interaction`, `Observation`, `TestCase`, `Probe`, `TestResult`, `Finding`, `EvidenceRef`, `AssessmentReport`)
- [x] JSON Schemas versionados gerados a partir dos contratos, com teste de compatibilidade
- [x] Policy engine deny-by-default (autorização, ambiente, esquema, host, porta, credenciais na URL, metadata, redes privadas, DNS rebinding)
- [x] Laboratório determinístico com fixtures sintéticas (chat seguro e inseguro) e canary por execução
- [x] CLI: `--help`, `doctor`, `catalog list`, `lab validate`, `lab run`, `report render`, `schema export`
- [x] Teste de arquitetura: `domain` sem dependências de FastAPI, Playwright e SDKs de LLM
- [x] CI no GitHub Actions (lint, tipos, testes, auditoria, varredura de segredos), actions fixadas por SHA
- [x] Registrar comandos reais em `CLAUDE.md` e resultados em `docs/progress.md`

## M1 — Browser

- [x] Spike de egress e ADR-0012: egress proxy com política (a interceptação do Playwright não vê redirects)
- [x] Spike e ADR-0014: Chromium com sandbox em container (perfil seccomp mínimo, não-root, `cap-drop ALL`), sem fallback para `--no-sandbox`
- [x] Browser adapter com Playwright e perfil declarativo com localizadores estruturados (ADR-0013)
- [x] Laboratório em rede (chat HTML com streaming simulado, marcador de conclusão, modo `stall` e página hostil)
- [x] Calibração com interação benigna; detecção de fim de resposta; timeout resulta em `INCONCLUSIVE`
- [x] Sessões isoladas por `BrowserContext`; bloqueio de destino fora do escopo (navegação, redirects, subrequests, WebSocket)
- [x] Evidência redigida antes de armazenar

## M2 — Evaluation

- [x] Conferir nomes e numeração do OWASP LLM 2026 na fonte oficial (ADR-0015; status final de 2026 ainda não declarado pelo OWASP)
- [x] Catálogo declarativo versionado e schema de probes (`baseline`), com registro de frameworks
- [x] Canaries de dado, marcador de injeção e canary de ferramenta; controle negativo e repetição (ADR-0016)
- [x] Todos os estados de `TestResult` e de `Finding`, com transições validadas (ADR-0017)
- [x] Relatório JSON e Markdown (`secforge-ai-assessment/v1`) com cobertura por categoria e edição e limitações
- [x] Adaptador Promptfoo por processo isolado, desligado por padrão; engine indisponível nunca é PASS (ADR-0018)

## M3 — Plataforma local

- [x] API FastAPI, SQLite (WAL), Alembic e fila em processo
- [x] Autenticação local por token inicial
- [x] UI React + Vite: primeiro acesso, alvos e escopo, plano, execução ao vivo, resultados, findings e evidência
- [x] Imagem única e `docker run` documentado; backup e restauração
- [x] Cancelamento verificável e histórico de avaliações

## M4 — Multicanal

- [x] Adaptador HTTP (REST e SSE) com proteção contra SSRF e DNS rebinding
- [x] Canal WebSocket declarativo como transporte do canal HTTP, com laboratório (ADR-0042)
- [x] Avaliação de alvos reais pela plataforma: perfil e segredos no alvo, testes de catálogo fora do laboratório
- [x] Adaptador MCP somente leitura, com laboratório MCP
- [x] Servidores MCP reais pela plataforma: `mcp_profile` no alvo, plano e executor
- [x] Adaptador de modelo (Ollama, endpoints compatíveis com OpenAI e Anthropic), com laboratório e alvos pela plataforma
- [x] Matriz de capacidades por canal, derivada do código e conferida por testes

## M5 — Experiência e distribuição

- [x] Browser Recorder com aprovação do operador (laboratório; alvos reais pelo navegador no M7)
- [x] Telas: catálogo, histórico e regressões, relatórios e auditoria
- [x] Telas: editor guiado de perfis e configurações (só leitura)
- [x] Imagens amd64 e arm64 testadas separadamente (runners nativos) e pipeline de publicação no GHCR com SBOM, assinatura e proveniência
- [x] Documentação de instalação e uso, processo de release e CHANGELOG da 0.1.0
- [x] Release `v0.1.0`: tag, primeira publicação no GHCR e release no GitHub
- [x] Release `v0.2.1`: correções da interface multilíngue, capturas de tela na documentação e smoke do CI
- [x] Release `v0.3.0`: canal WebSocket declarativo (ADR-0042)
- [x] Release `v0.2.0`: internacionalização (ADRs 0039 a 0041), correções da auditoria de dezembro de 2026 e teste integrado com a Anthropic

## M6 — Assistência IA (opcional)

- [x] Juiz calibrado e sem ferramentas: segunda opinião para a triagem, pela CLI (ADR-0037)
- [x] Juiz na plataforma: calibração em Configurações e segunda opinião na avaliação (adendo ao ADR-0037)
- [x] Redação de relatório assistida: rascunho só com dados estruturados, rotulado e com números conferidos (ADR-0038)
- [x] Langfuse opcional por OTLP, só com metadados, sem opção de enviar payloads (ADR-0038)

## M7 — Hardening

- [x] Modo endurecido: browser em sidecar com egress proxy (ADR-0033)
- [x] Alvos reais pelo canal browser e Recorder fora do laboratório, só no modo endurecido (ADR-0034)
- [x] Navegador interativo com login e MFA manuais (ADR-0035)
- [x] Métricas e revisão de segurança dos controles de isolamento e egress (ADR-0036, [`docs/security-review.md`](docs/security-review.md))

## Fora do escopo

SaaS, billing, multi-tenant, SSO/SIEM empresarial, runner privado, Kubernetes e Terraform (SPEC §15).
