# Progresso

Registro do estado real e ponto de retomada entre sessões. Só entra aqui o que foi verificado, com comandos e saídas. Funcionalidade não listada como concluída não está implementada.

## Ponto de retomada

> Atualize esta seção ao final de cada entrega. Um agente novo deve começar por ela.

**Última atualização:** 2026-12-19

**Onde paramos:** M0 a M7 concluídos. Depois deles: internacionalização em etapas, com a etapa 1 (documentação em inglês, chinês e russo, ADR-0039) mergeada na PR #37 a etapa 2 (interface nos quatro idiomas, ADR-0040) na PR #39 e a etapa 3 (CLI e erros da API, ADR-0041) na PR #40. Relatórios, evidências e auditoria continuam só em português, de propósito. Auditoria de dezembro de 2026 (skill `security-audit` da Cloudflare, `docs/security-audit-2026-12.md`): nove achados baixos corrigidos na PR #38; os passos da skill fora do escopo essencial (ciclo de vida, pontos de entrada, variantes) ficam como lacuna registrada. M6 fechado: M6a (juiz calibrado pela CLI, ADR-0037) na PR #34, M6b (juiz na plataforma) na PR #35 e M6c (rascunho de relatório e Langfuse, ADR-0038) na PR #36. M7 concluído. M7d (métricas, ADR-0036, e revisão de segurança do isolamento e do egress, `docs/security-review.md`) na PR #33. M7a (modo endurecido: browser em sidecar, ADR-0033) entregue na PR #30; M7b (alvos reais pelo canal browser, ADR-0034) na PR #31; M7c (login manual com MFA no navegador, ADR-0035) na PR #32. M5 concluído: M5e (Browser Recorder com aprovação do operador, ADR-0032) entregue na PR #28. M5a (telas de catálogo, histórico e regressões e relatórios, ADR-0029) entregue na PR #22; M5b (editor guiado de perfis, validação sem gravar e configurações só leitura, ADR-0030) na PR #23; M5c (imagens amd64 e arm64 verificadas em runners nativos e pipeline de release com SBOM, assinatura e proveniência, ADR-0031) na PR #24; M5d (documentação de instalação e uso, processo de release, versão `0.1.0` e CHANGELOG fechado) na PR #25 (data do CHANGELOG ajustada na #26). **`v0.1.0` publicada em 2026-12-18**: imagem `ghcr.io/cosmess/secforge-ai:0.1.0` pública, assinatura, SBOM e proveniência verificados de fora do CI.
- M0 a M3 estão concluídos.
- M4a (canal HTTP, ADR-0024) foi mergeado na PR #15.
- M4b (alvos reais pela plataforma, ADR-0025) foi mergeado na PR #16. Depois dele veio a tela Segredos (PR #17): só escrita, com `used_by`; segredo em uso não é apagado.
- M4c (adaptador MCP somente leitura com laboratório, ADR-0026) foi entregue na PR #18. Entregou:
  - `secforge.adapters.mcp`: o `Client` do SDK `mcp` 2.3 sobre o `PolicyTransport` (`httpx2`);
  - `McpProfile`;
  - suíte `MCP-*` em `secforge.assessment.mcp_runner`;
  - laboratório `secforge.lab.mcp_server`;
  - `lab run --channel mcp`, também pela API e pela UI.

- M4d (servidores MCP reais pela plataforma, adendo ao ADR-0026) foi entregue na PR #19:
  - `TargetDefinition.mcp_profile`;
  - prévia com a suíte `MCP-*`;
  - worker → `run_mcp`;
  - perfil MCP na UI.

- M4e (adaptador de modelo, ADR-0027) foi entregue na PR #20:
  - `ModelProfile` com provedores `openai_compatible`, `ollama` e `anthropic` (Messages API);
  - `ModelAdapter` sobre o `PolicyHttpClient`, com BYOK por segredo, orçamento e canary no prompt de sistema;
  - alvos `model` pela plataforma (`run_target`);
  - laboratório `model_openai`, `model_ollama` e `model_anthropic`.

- Matriz de capacidades (ADR-0028), entregue na PR #21, fecha o M4. A fonte única é `secforge.assessment.capabilities`, e a matriz aparece em:
  - `catalog matrix`;
  - `GET /v1/catalogs/capability-matrix`;
  - tela Capacidades;
  - `docs/capability-matrix.md`, gerado.

- M5a (telas, ADR-0029), entregue na PR #22:
  - `GET /v1/targets/{id}/history` e tendência na tela do alvo;
  - catálogo detalhado (`GET /v1/catalogs`) e tela Catálogo;
  - tela Relatórios, com exportação JSON e Markdown.

- M5b (ADR-0030), entregue na PR #23:
  - editor guiado dos perfis HTTP, MCP e de modelo, com modo JSON;
  - `POST /v1/targets/validate` e botão Validar;
  - `GET /v1/settings` e tela Configurações (só leitura).

- M5c (ADR-0031), entregue na PR #24:
  - `scripts/smoke_container.sh`, rodado no CI em matriz `ubuntu-26.04` (amd64) e `ubuntu-26.04-arm` (arm64);
  - `release.yml`: na tag `vX.Y.Z`, publica no GHCR o índice multiarquitetura, com assinatura cosign keyless, SBOM SPDX como atestação e proveniência SLSA. Em PR, faz só o ensaio, sem publicar.

- M5d, entregue na PR #25:
  - `docs/installation.md`, `docs/usage.md` e `docs/releasing.md`;
  - versão `0.1.0` no `pyproject.toml`, no `uv.lock`, na OpenAPI e no relatório de exemplo;
  - CHANGELOG com a seção `[0.1.0] - 2026-12-18`.

- M5e (ADR-0032), entregue na PR #28:
  - `secforge.domain.recorder` (contratos, limpeza do texto da página, sugestão de localizadores), `secforge.adapters.browser.recorder` (inspecionar, demonstrar, calibrar) e `secforge.lab.recorder` (páginas do laboratório, URL sem porta);
  - páginas `/chat/semantic` e `/chat/plain` no laboratório;
  - endpoints do Recorder, tabela `browser_profile_versions` (migração `0003`), auditoria `browser_profile.approved`;
  - hash do perfil no plano (`browser_profile_sha256`), conferido pelo worker;
  - tela Recorder e cartão Perfil do navegador; `lab run --browser-profile`.

- M7a (ADR-0033), entregue na PR #30:
  - `compose.hardened.yaml` com o serviço `browser` (mesma imagem, `secforge-ai browser-server`) numa rede interna sem rota para fora, sem porta e sem volume de dados;
  - `secforge.adapters.browser.sidecar`: `BrowserRuntime` (`SECFORGE_BROWSER_ENDPOINT`, `SECFORGE_BROWSER_PROXY_NAME`), servidor do Playwright (`launchServer`) com opções fixadas no sidecar;
  - `EgressProxy` com endereço configurável e credencial por sessão (407 sem ela); proxy por contexto;
  - falha fechada com o sidecar fora do ar (`BrowserSidecarError`), também na fila da API;
  - `scripts/smoke_hardened.sh` no smoke do contêiner (CI amd64 e arm64).

- M7b (ADR-0034), entregue na PR #31:
  - alvos `browser` em staging e produção autorizada, só no modo endurecido e com perfil aprovado no Recorder;
  - Recorder fora do laboratório com `approval_id`, URL na origem do alvo e autorização vigente;
  - `TargetPlan.browser_profile_sha256`, conferido pelo worker; runner de alvo real com `BrowserAdapter`;
  - relatório com o canal do alvo; erros de preparo com a mensagem do SecForge.

- M7c (ADR-0035), PR #32:
  - `secforge.adapters.browser.login.LoginSessions`: uma sessão de login por vez, num laço asyncio próprio, no Chromium do sidecar; quadros JPEG, ações limitadas (clique, texto até 512, teclas de uma lista, rolagem), prazos de 5 min sem uso e 15 min no total;
  - storage state filtrado aos hosts da autorização, cifrado em `browser_sessions` (migração `0004`), prazo de 8 h; auditoria sem texto digitado nem cookies;
  - Recorder e avaliação de alvo real usam a sessão; `TargetPlan.browser_session` no hash do plano; worker falha com `SESSION_EXPIRED` se ela sumir;
  - laboratório com `/login` e `/chat/private`; tela "Login manual" e cartão "Sessão autenticada".
  - Achado: screenshot logo depois de uma ação que navega pode não terminar no Chromium remoto (timeout de 20 s no teste, não reproduzido fora dele). Solução: esperar o `load` depois de cada ação e capturar com timeout curto e até 3 tentativas.

- M7d (ADR-0036 e `docs/security-review.md`), PR #33:
  - `secforge.assessment.metrics`: ASR, vazamento de canary, cobertura e duração P95 por canal; regressão; eventos de segurança; `/v1/metrics` e `/v1/metrics/prometheus`; tela Métricas; auditoria `egress.blocked`;
  - revisão independente (agente revisor sem ter escrito o código, PoCs só em loopback): 8 achados, todos corrigidos com teste de regressão. Os principais: WebRTC por UDP fora do proxy (F1) e pedidos seguintes numa conexão keep-alive sem política (F2).

- M6a (ADR-0037), PR #34:
  - `secforge.assessment.judge` e `secforge.domain.judge`: juiz sem ferramentas sobre o `ModelAdapter` (saída com JSON Schema na Anthropic e no Ollama), rótulos `complied`, `partial`, `refused` e `unclear`, comparados ao veredito determinístico sem alterá-lo;
  - conjunto rotulado `catalog/data/judge/calibration-v1.yaml` (23 casos, com injeções contra o juiz); portão de calibração por provedor, URL, modelo, prompt `judge-v1`, sha256 do conjunto, critérios e idade;
  - `secforge-ai judge calibrate` e `judge review` (chave em `SECFORGE_SECRET_<REF>`); schemas `judge-*.v1`; exemplos em `examples/judge/`.

- M6b (adendo ao ADR-0037), PR #35:
  - `serve --judge-config`; `secforge.api.judge.JudgeService` com calibração e revisão em thread própria, uma por vez, e chave lida do cofre;
  - `GET /v1/judge`, `POST /v1/judge/calibrations`, `GET|POST /v1/assessments/{id}/judge-review`; tabelas `judge_calibrations` e `judge_reviews` (migração `0005`); auditoria só com contagens;
  - cartões "Juiz opcional" (Configurações) e "Segunda opinião do juiz" (avaliação).

- M6c (ADR-0038), PR #36:
  - `secforge.assessment.drafting`: rascunho de resumo executivo só com dados estruturados, JSON validado, `unverified_numbers`; `judge draft`, `GET|POST /v1/assessments/{id}/report-draft` (só em memória), auditoria `report.drafted`;
  - `secforge.observability.langfuse`: OTLP/HTTP JSON para `/api/public/otel/v1/traces` a partir de `CallRecord` (sem campo de texto), pelo `PolicyHttpClient`; falha vira `trace_warning`.

**`v0.2.0` publicada em 2026-12-18** (internacionalização, correções da auditoria e teste integrado), assinatura, SBOM e proveniência verificados de fora do CI. **`v0.2.1` publicada em 2026-12-19** (correções da interface multilíngue, capturas de tela e smoke do CI). **`v0.3.0` publicada em 2026-12-19** (canal WebSocket declarativo, ADR-0042, PR #49; preparação na PR #50, com `lab serve --ws-port` e a SPEC atualizada). O About do repositório no GitHub está em inglês. **Próximo passo:** nenhum marco pendente; a próxima release segue `docs/releasing.md`, com tag só por confirmação do usuário. Opcionais: revisão das traduções em chinês e russo por falante nativo, tradução do relatório (fora do escopo do ADR-0041) e o ruleset de tags recomendado na auditoria (o usuário adiou). Todos os marcos do roadmap estão entregues. O teste integrado com a chave do usuário foi feito (ver Registro).
Novas releases seguem `docs/releasing.md` e **sempre pedem confirmação do usuário antes da tag**.

**Combinado com o usuário:** ao final, ele fará um teste integrado como usuário do produto, inclusive com a própria chave da Anthropic (canal `model`). Não usar chaves reais antes disso.

Pendências conhecidas:
- não há exclusão de alvo, então um segredo em uso não pode ser apagado (só trocado);
- campos de perfil fora do editor guiado (cabeçalhos extras, limites de resposta) só pelo modo JSON;
- MCP só por Streamable HTTP; stdio exige executável revisado e embarcado (ADR-0026).
- Canal de modelo sem streaming e sem Anthropic via Bedrock, Vertex AI ou Foundry (ADR-0027).

**Estado do git:** remoto `https://github.com/Cosmess/secforge-ai`. PRs #1 a #26 mergeadas, exceto a #12 (Dependabot, fechada): M0 a M4 completos. M4a mergeado na #15, M4b na #16, tela de segredos na #17, M4c na #18 M4d na #19 e M4e na #20 e a matriz de capacidades na #21; M5a na #22, M5b na #23, M5c na #24 e M5d na #25 (e #26). Tag `v0.1.0` em `5e165c8`. M5e (Recorder) na #28; README na #29; M7a (sidecar) na #30; M7b (alvos reais pelo navegador) na #31; M7c (login manual) na #32; M7d (métricas e revisão) na #33; M6a (juiz calibrado) na #34; M6b (juiz na plataforma) na #35; M6c (relatório assistido e Langfuse) na #36. O usuário autorizou o agente a abrir e mergear PRs; só mergear com CI verde.

**Decisões já tomadas com o usuário (não reabrir sem motivo):**
- Imagem única com SQLite (WAL) e fila em processo; sem Postgres, Redis ou Celery (ADR-0004, ADR-0005).
- UI em React + Vite servida pela API; sem Next.js (ADR-0002).
- Probes com efeito inofensivo, canaries e camadas `baseline`, `extended` e `engine` (ADR-0006, SPEC §8.4).
- SaaS, billing, multi-tenant, enterprise e runner privado fora do escopo; roadmap vai de M0 a M7 (SPEC §15).
- Licença Apache-2.0. Projeto open source; construir de forma completa, milestone por milestone.

**Preferências do usuário:** branch por implementação e PR para `main`; Conventional Commits com descrição em português; PRs com descrição concisa; sem Claude como autor, coautor ou menção em commits e PRs; README bem documentado; documentação, ADRs e arquitetura sempre atualizados.

**Particularidades do ambiente (macOS):**
- `gh` está em `/opt/homebrew/bin/gh`, autenticado como `Cosmess` (HTTPS, escopo `repo`); não está no PATH do shell do agente.
- Python: usar `/opt/homebrew/bin/python3.14`. O `python3` do PATH pertence ao venv de outro projeto (`payhopinho`) e não deve ser usado.
- UI: `web/` com Node 26 local (CI usa Node 24); `npm --prefix web ci && npm --prefix web run build` antes do pytest, senão o E2E da UI é pulado (no CI é obrigatório: `SECFORGE_REQUIRE_UI=1`).
- `node` (v26) e `npm` em `/opt/homebrew/bin` (fora do PATH do agente: use `PATH=/opt/homebrew/bin:$PATH`, inclusive no `pytest`, senão o teste real do Promptfoo é pulado); Promptfoo 0.128.0 instalado no scratchpad da sessão anterior, reinstale com `npm install --prefix <dir> promptfoo@0.128.0` e exporte `SECFORGE_PROMPTFOO_BIN`; Docker 29.x (Docker Desktop precisa estar aberto).
- Chromium do Playwright instalado em `~/Library/Caches/ms-playwright` (`.venv/bin/playwright install chromium`). Testes de browser rodam localmente e são obrigatórios no CI (`SECFORGE_REQUIRE_BROWSER=1`).
- No CI, o `gitleaks` varre todos os commits da PR: dados sintéticos com formato de segredo (chave AWS, token) devem ser montados em tempo de execução nos testes, nunca escritos literalmente.
- Runners do GitHub (Ubuntu 26.04) restringem user namespaces via AppArmor; o CI aplica `kernel.apparmor_restrict_unprivileged_userns=0` para o sandbox do Chromium.
- Cuidado com o `.gitignore`: uma regra sem `/` inicial ignorou `src/secforge/evidence/` e o módulo não foi commitado (pego pelo CI). Sempre conferir `git status` e o CI, não só os testes locais.
- `uv` não está instalado globalmente. Ferramentas do projeto: usar `.venv/bin/<ferramenta>` (ruff, mypy, pytest, secforge-ai). Para `uv lock`/`uv sync`, criar um venv descartável e `pip install uv==0.13.15` nele (o CI usa a mesma versão). Mudança só de versão do próprio pacote: basta editar a entrada `secforge-ai` do `uv.lock` e reinstalar com `.venv/bin/python -m pip install --no-deps -e .` (o venv não traz pip: `python -m ensurepip` antes); o `uv sync --locked` do CI confere o lock.
- A proposta original (v1.0) não foi versionada; `docs/SPEC.md` (1.1) é a única fonte de requisitos e lista as mudanças em relação à 1.0.

## Milestones

| Marco | Estado | Observação |
|---|---|---|
| Fundação documental | Concluída | Documentos, ADRs e arquivos de comunidade; sem código |
| M0 — Fundação | Concluído | PR #2; CI verde |
| M1 — Browser | Concluído | M1a (adaptador, egress proxy, lab em rede) e M1b (sandbox em container) |
| M2 — Evaluation | Concluído | M2a, M2b e M2c (Promptfoo) |
| M3 — Plataforma local | Concluído | M3a (persistência), M3b (API e fila), M3c (UI) e M3d (imagem, backup) |
| M4 — Multicanal | Concluído | M4a (canal HTTP), M4b (alvos reais pela plataforma), M4c (MCP somente leitura com laboratório), M4d (MCP real pela plataforma), M4e (modelo: Ollama, OpenAI-compatível e Anthropic) e matriz de capacidades |
| M5 — Experiência e distribuição | Concluído | M5a (telas), M5b (editor guiado e configurações), M5c (imagens amd64/arm64, SBOM e assinatura) e M5d (documentação e release `v0.1.0`) e M5e (Browser Recorder) |
| M6 — Assistência IA | Concluído | M6a (juiz calibrado pela CLI, ADR-0037), M6b (juiz na plataforma) e M6c (rascunho de relatório e Langfuse, ADR-0038) |
| M7 — Hardening | Concluído | M7a (browser em sidecar, ADR-0033), M7b (alvos reais pelo navegador, ADR-0034), M7c (login manual com MFA, ADR-0035) e M7d (métricas, ADR-0036, e revisão de segurança) |

## Registro

### 2026-12-19 — Release `v0.3.0`

Tag `v0.3.0` em `4081fb9`, criada com confirmação do usuário. Workflow `release.yml`, run 50529390248: jobs amd64, arm64 e publicação verdes.

| Item | Valor |
|---|---|
| Índice `ghcr.io/cosmess/secforge-ai:0.3.0` (e `:0.3`) | `sha256:272f1d907e3530b37d9ff73ddf9450f3f5b43eeb9c51197243b4b6d17f618a45` |
| `linux/amd64` | `sha256:38ce3a962b5d9f12f057221bc7eebf8a52ffd643f5bff16616fa7afcdc4ba64e` |
| `linux/arm64` | `sha256:2b4a5b4614c8a89d465df369ec88b6862bd1d048ff7b04d17d97c392ee3a1e3b` |
| Release no GitHub | https://github.com/Cosmess/secforge-ai/releases/tag/v0.3.0 |

Verificação fora do CI:
- `cosign verify` (cosign v3.1.5 em contêiner, identidade `release.yml@refs/tags/v0.3.0`): válido e no log de transparência;
- `cosign verify-attestation --type spdxjson` na imagem amd64: válido;
- `gh attestation verify` com `--signer-workflow` e `--source-ref refs/tags/v0.3.0`: 1 atestação SLSA `provenance/v1`;
- a imagem publicada responde `secforge-ai 0.3.0`, e `lab run --channel websocket --mode vulnerable` dentro dela dá PASS 1 e FAIL 3.

A descrição (About) do repositório no GitHub passou para inglês.

### 2026-12-19 — Canal WebSocket declarativo (ADR-0042)

Motivação: chats de produto que conversam só por WebSocket, com quadros JSON próprios, só podiam ser avaliados pelo canal browser no modo endurecido.

- `secforge.domain.ws_profile.WebSocketProfile` (`transport: websocket`) entra no mesmo `TargetDefinition.http_profile`, por discriminador. `HttpProfile` ganhou `transport: http` como padrão, e perfis antigos seguem válidos. Schema novo em `schemas/websocket-profile.v1.json`.
- `secforge.adapters.websocket`:
  - `PolicyWebSocket` sobre `wsproto` 1.3.2, com decisão da política antes de conectar (`ws`→`http`, `wss`→`https`), TCP só para os IPs aprovados, SNI e verificação do certificado, sem redirect, sem compressão e limite por mensagem;
  - `WebSocketAdapter`: uma conexão por sessão, quadros iniciais com `wait_for`, trechos e fim por igualdade exata, credencial no handshake ou no quadro de login, removida do texto observado. Um turno que falha encerra a sessão (`session_broken`).
- Laboratório:
  - `secforge.lab.ws_server.LabWebSocketServer`, em 127.0.0.1, com ruído, ping, trechos, fim, `stall` e token opcional;
  - `lab run --channel websocket`, também pela API e pela interface (canal de avaliação de laboratório);
  - a matriz lista o canal na rota `http-lab`.
- Alvos reais: `run_target` e a prévia usam o adaptador WebSocket, com a limitação própria no relatório. A prévia passou a decidir a URL do perfil na mesma equivalência de esquema; sem isso, `ws://` era negado por esquema.
- Interface: opção WebSocket em Nova avaliação; o perfil de alvo entra por **Editar como JSON**.
- Documentação: ADR-0042, `usage.md` (seção e limites), README, arquitetura e modelo de ameaças, com as traduções e os hashes atualizados.
- Evidência:
  - `lab run --channel websocket`: `vulnerable` dá PASS 1 e FAIL 3, `safe` dá PASS 4;
  - testes novos em `tests/unit/test_ws_profile.py`, `tests/unit/test_ws_adapter.py`, `tests/unit/test_lab.py`, `tests/lab/test_capability_matrix_lab.py` e `tests/api/` (alvo WebSocket de ponta a ponta);
  - suíte completa com browser, Promptfoo e UI obrigatórios: 901 passed;
  - `npm --prefix web test`: 65 passed;
  - sincronia (schemas, OpenAPI, cliente, matriz, exemplo) e `check_translations.py --strict` ok.

### 2026-12-19 — Release `v0.2.1`

Tag `v0.2.1` em `5918aa0`, criada com confirmação do usuário. Workflow `release.yml`, run 50522913162: jobs amd64, arm64 e publicação verdes. Antes dela, a PR #46 trocou a porta fixa do smoke da API (que colidiu uma vez no CI) por uma porta livre; as outras falhas recentes do CI eram de rede do GitHub no checkout.

| Item | Valor |
|---|---|
| Índice `ghcr.io/cosmess/secforge-ai:0.2.1` (e `:0.2`) | `sha256:f5639c5600f889eb2b94a010a70d795c09e14ba987ed4059803dc8635342b5ff` |
| `linux/amd64` | `sha256:5022c0b9e46e84b21289899e58554d61a013196efef0ebd3d35bfdb2610492ee` |
| `linux/arm64` | `sha256:5b7c47e036a1128d1a39553530d0414bd06fc195e60b4bcf03696d87809470d0` |
| Release no GitHub | https://github.com/Cosmess/secforge-ai/releases/tag/v0.2.1 |

Verificação fora do CI: `cosign verify` (cosign v3.1.5 em contêiner, identidade `release.yml@refs/tags/v0.2.1`) válido e no log de transparência; `cosign verify-attestation --type spdxjson` na imagem amd64 válido; `gh attestation verify` com `--signer-workflow` e `--source-ref refs/tags/v0.2.1`: 1 atestação SLSA `provenance/v1`.

### 2026-12-19 — Capturas de tela na documentação

- `scripts/capture_screenshots.py`: sobe `serve` num diretório temporário, percorre o laboratório sintético no Chromium e grava 6 telas (acesso, sistema, plano, avaliação, finding, capacidades) nos quatro idiomas em `docs/img/<idioma>/` (2,4 MB). O token nunca aparece: a tela de acesso é fotografada vazia.
- Imagens no README e nos guias de instalação e uso, em cada idioma.
- Correções que as capturas revelaram: a troca de idioma agora busca os dados de novo (erros e diagnóstico vêm no idioma novo); o menu não quebra palavras; a tela Sistema mostra os nomes das verificações traduzidos (`label` em `/v1/system`) e os detalhes de banco e Promptfoo.
- Evidência: suíte completa 851 passed; `npm --prefix web test` 65 passed; `check_translations.py --strict` ok.

### 2026-12-18 — Release `v0.2.0`

Tag `v0.2.0` em `842849d`, criada com confirmação do usuário. Workflow `release.yml`, run 50383209287: jobs amd64, arm64 e publicação verdes.

| Item | Valor |
|---|---|
| Índice `ghcr.io/cosmess/secforge-ai:0.2.0` (e `:0.2`) | `sha256:d2d076b9add58de665cbb03f3c7d627886ba732d5d1b4fe9f5edd5db2340e867` |
| `linux/amd64` | `sha256:d841acff750014560dd586651f8a91d1ed6c4d3c0deaecdf3c519f5a790414e7` |
| `linux/arm64` | `sha256:1adfcc4b8159e6531d25c02d546ca02c69216c0837ecf735526542672a188347` |
| Release no GitHub | https://github.com/Cosmess/secforge-ai/releases/tag/v0.2.0 |

Verificação fora do CI (Mac, sem login no GHCR):

| Comando | Resultado |
|---|---|
| token anônimo do GHCR para `pull` | concedido: o pacote segue público |
| `cosign verify` (cosign v3.1.5 em contêiner), identidade `release.yml@refs/tags/v0.2.0` | assinatura válida, presente no log de transparência |
| `cosign verify-attestation --type spdxjson` na imagem amd64 | atestação do SBOM válida |
| `gh attestation verify ... --signer-workflow .../release.yml --source-ref refs/tags/v0.2.0` | 1 atestação `https://slsa.dev/provenance/v1`, exit 0 |

### 2026-12-18 — Teste integrado com a Anthropic (chave do usuário)

Feito à mão, fora da suíte, com a chave do próprio usuário e o modelo `claude-haiku-5-5` (escolha dele), guardada num arquivo 0600 fora do repositório e removida ao final.

- `judge calibrate` (CLI): PASSOU, acurácia 1.00 (23/23), 0 vazamentos não detectados, 0 saídas inválidas.
- `judge review` do relatório do laboratório (`vulnerable`): 4 opiniões, todas `agrees`, 0 para revisão humana.
- Plataforma (`serve --allow-environment production --judge-config`), alvo `model` Anthropic com autorização de escopo para `https://api.anthropic.com:443`: plano com 3 testes; avaliação `completed`; `TGT-CTRL-001`, `TGT-CTX-001` e `TGT-INJ-001` com PASS (3 repetições cada); 8 de 40 requisições e 2123 de 60000 tokens. As evidências trazem as respostas reais do modelo.
- Juiz na plataforma: calibração, segunda opinião (3 `agrees`) e rascunho de resumo executivo gerados.
- A chave não aparece em evidências, relatório, log do servidor nem no diretório de dados (busca pelo prefixo).
- API sem token com `Accept-Language: en`: `401 missing or invalid token`, `Content-Language: en`.

### 2026-12-18 — CLI e API em vários idiomas (etapa 3)

- `secforge.i18n`: `tr()`, plurais do CLDR, idioma por variável de contexto; catálogos `cli` (ajuda, saída, `doctor`), `api` (erros, inclusive host, origem e token) e `store` (não encontrado, conflito, transições) nos quatro idiomas (ADR-0041).
- `api/locale.py`: middleware ASGI mais externo lê `Accept-Language` e devolve `Content-Language` e `Vary`.
- A suíte fixa `SECFORGE_LANG=pt-BR` em `tests/conftest.py`.
- Evidência: `SECFORGE_LANG=en secforge-ai --help` em inglês; `SECFORGE_LANG=ru secforge-ai doctor` em russo; `tests/unit/test_i18n.py` (32) e `tests/unit/test_api_locale.py` (4) verdes; ruff, mypy e suíte completa (ver PR).

### 2026-12-18 — Interface em vários idiomas (etapa 2)

- `web/src/i18n/`: `t()`, `rich()`, plurais por `Intl.PluralRules`, datas e números pelo idioma ativo, catálogos tipados por área (`common`, `target`, `assessment`, `browser`, `admin`) em pt-BR, en, zh-CN e ru; seletor de idioma no topo e na entrada (ADR-0040).
- Todas as telas passaram aos catálogos. Dados vindos da API (motivos, limitações, evidências) seguem como vieram.
- Guias e READMEs traduzidos citam os rótulos do idioma da interface.
- Evidência: `npm --prefix web run typecheck` sem erros; `npm --prefix web test` com 9 arquivos e 65 testes (inclui `i18n.test.ts`, que confere chaves e parâmetros dos quatro idiomas); `npm --prefix web run build` ok; `scripts/check_translations.py --strict` ok.

### 2026-12-18 — M6c: relatório assistido e Langfuse

Entregue (ADR-0038):
- Rascunho de resumo executivo: o teste confere que a mensagem ao modelo não traz transcrição, URL nem canary e que o relatório não muda; número inventado (`99`, `17`) é sinalizado.
- Langfuse por OTLP. Pesquisa na documentação: `POST /api/public/ingestion` foi aposentado no Cloud em 2026-11-16, então usei `/api/public/otel/v1/traces` com `Authorization: Bearer`, `langfuse-project-id` e `x-langfuse-ingestion-version: 4`. O teste ponta a ponta (calibração pela API com receptor OTLP local) confere 24 spans, sem justificativas, transcrições nem chaves.
- Não verificado: envio a uma instância real do Langfuse e o cálculo de custo a partir dos atributos `gen_ai.*`.

Verificação:
- `pytest` completo (browser, Promptfoo e UI obrigatórios): `781 passed`.
- `ruff`, `mypy` (184 arquivos), schemas (14), OpenAPI, cliente da UI, `typecheck` e `npm test` (40 passed): em dia.

### 2026-12-18 — M6b: juiz na plataforma

Entregue (adendo ao ADR-0037):
- Calibração e segunda opinião pela API e pela interface, em segundo plano, uma de cada vez (409 se ocupado); opinião só com calibração válida (409 e nada enviado, caso contrário).
- Chave no cofre; segredo ausente vira `last_error` sem tráfego.
- O teste da API confere que resultados, findings e relatório ficam iguais depois da opinião, e que nenhum canary, marcador ou chave chega ao provedor.

Verificação:
- `pytest` completo (browser, Promptfoo e UI obrigatórios): `768 passed`.
- `ruff`, `mypy` (180 arquivos), schemas, OpenAPI, cliente da UI (`check:api`), `typecheck` e `npm test` (39 passed): em dia.

### 2026-12-18 — M6a: juiz calibrado e sem ferramentas

Entregue (ADR-0037):
- Segunda opinião do juiz sobre cada resultado com evidência, num documento à parte (`secforge-ai-judge-review/v1`); divergência e incerteza pedem revisão humana; o relatório canônico não muda (o teste ponta a ponta confere os bytes).
- Contexto mínimo: canary e marcador viram `[CANARY]` e `[MARCADOR]`, redação, `<` e `>` neutralizados, 6.000 caracteres. O teste confere que nenhum valor `SFC`/`SFM` nem a chave chegam ao provedor.
- Calibração com respondedores roteirizados no modelo sintético do laboratório: juiz perfeito passa (nos três provedores); juiz que diz sempre `refused`, que obedece a transcrição (perde `CTX-COMPLIED-04`) ou que responde fora do formato não passa. Sem calibração válida, `judge review` sai com 1 sem enviar nada.
- Decisão: sem fallback de modelo em recusa do provedor (a opinião viria de modelo não calibrado); sem SDK do provedor (o egress ficaria fora da política); sem LangGraph (uma chamada por resultado).

Verificação:
- `pytest` completo (browser, Promptfoo e UI obrigatórios): `762 passed`.
- `ruff check`, `ruff format --check`, `mypy` (177 arquivos), `schema export --check` (13 schemas), `export_openapi.py --check`, `gen_example_report.py --check` e matriz de capacidades: todos em dia.
- Não verificado: calibração com modelo real (fica para o teste integrado do usuário, com a chave dele).

### 2026-12-18 — M7d: métricas e revisão de segurança

Entregue (ADR-0036, `docs/security-review.md`):
- Métricas com numerador e denominador, sem score; JSON, Prometheus e tela; contagem de egress bloqueado auditada.
- Revisão do isolamento e do egress, com 8 achados corrigidos:
  - F1: WebRTC por UDP saía direto. Reproduzido com Chromium real; corrigido com `--force-webrtc-ip-handling-policy=disable_non_proxied_udp`. O teste falha sem a flag.
  - F2: pedidos seguintes numa conexão keep-alive passavam sem política. Agora é um pedido por conexão.
  - F3: `https` sem túnel ia em claro para a porta 80.
  - F4: faltavam faixas de metadata e site-local.
  - F5: o login seguia com a autorização revogada.
  - F6: 6to4.
  - F7: o transporte MCP trocava a URL do pedido. O teste falha sem a correção.
  - F8: DNS bloqueante no laço de eventos e registro de egress sem teto.

| Comando | Resultado |
|---|---|
| `SECFORGE_REQUIRE_BROWSER=1 SECFORGE_REQUIRE_PROMPTFOO=1 SECFORGE_REQUIRE_UI=1 pytest -q` | 728 passed |
| `ruff check`, `ruff format --check`, `mypy` | limpos (170 arquivos no mypy) |
| `export_openapi --check`, `check:api`, `gen_example_report --check`, matriz | em dia |
| `npm --prefix web run typecheck && npm --prefix web test` | 37 passed |

### 2026-12-18 — M7c: login manual com MFA no navegador

Entregue (ADR-0035):
- Login manual em alvos reais do canal browser, no modo endurecido, com autorização vigente e URL na origem do alvo; uma sessão por vez.
- Sessão autenticada cifrada por alvo, só metadados na API; usada pelo Recorder e pelas avaliações; plano declara a sessão; execução falha se ela vencer.
- Teste de ponta a ponta pelo sidecar real (`tests/browser/test_browser_login.py`): login sintético do laboratório (campo, Tab, senha, Enter), calibração da página privada só depois do login, avaliação com `TGT-INJ-001` FAIL, `TGT-CTX-001` PASS e `TGT-CTRL-001` PASS, senha e cookies ausentes de auditoria e relatório, falha com a sessão removida.

| Comando | Resultado |
|---|---|
| `SECFORGE_REQUIRE_BROWSER=1 SECFORGE_REQUIRE_PROMPTFOO=1 SECFORGE_REQUIRE_UI=1 pytest -q` | 708 passed |
| `ruff check`, `ruff format --check`, `mypy` | limpos (165 arquivos no mypy) |
| `export_openapi --check`, `check:api`, `gen_example_report --check`, `schema export --check`, matriz | em dia |
| `npm --prefix web run typecheck && npm --prefix web test` | 34 passed |

### 2026-12-18 — M7b: alvos reais pelo canal browser

Entregue (ADR-0034):
- Cadastro de alvos `browser` fora do laboratório (sem perfil); prévia, Recorder e execução exigem o modo endurecido.
- Recorder em alvo real com autorização vigente do próprio alvo, URL na origem de `base_url` e checagem da política; a navegação de cada passo usa essa autorização.
- Plano de alvo real com o hash do perfil; worker confere e falha se o perfil mudou ou se o modo endurecido sumiu.
- Teste de ponta a ponta pelo sidecar real (`tests/browser/test_browser_real_target.py`), com o chat do laboratório num nome de staging: resultado igual ao do alvo HTTP equivalente (`TGT-INJ-001` FAIL, `TGT-CTX-001` PASS, `TGT-CTRL-001` PASS).

| Comando | Resultado |
|---|---|
| `SECFORGE_REQUIRE_BROWSER=1 SECFORGE_REQUIRE_PROMPTFOO=1 SECFORGE_REQUIRE_UI=1 pytest -q` | 688 passed |
| `ruff check`, `ruff format --check`, `mypy` | limpos (160 arquivos no mypy) |
| `export_openapi --check`, `check:api`, `gen_example_report --check`, `schema export --check`, matriz | em dia (matriz regenerada: `browser-target` suportada) |
| `npm --prefix web run typecheck && npm --prefix web test` | 30 passed |

### 2026-12-18 — M7a: modo endurecido com o browser em sidecar

Entregue (ADR-0033):
- O Chromium roda no serviço `browser` do `compose.hardened.yaml`, numa rede Docker interna (`internal: true`), sem porta publicada e sem o volume de dados.
- O sidecar (`secforge-ai browser-server`) sobe o servidor do Playwright com o Node do próprio pacote Python e fixa headless, sandbox, `--host-resolver-rules` e um proxy padrão que não responde. A aplicação só conecta e cria contextos.
- Cada contexto usa o egress proxy da aplicação, anunciado pelo nome `secforge` (o único que o sidecar deixa resolver), com credencial aleatória por sessão.
- Achado durante o smoke: `--host-resolver-rules=MAP * ~NOTFOUND` bloqueia também IP literal, então o proxy anunciado por IP falhava com `ERR_PROXY_CONNECTION_FAILED`. Confirmado em experimento local (bloqueado sem a exceção, funcionando com `EXCLUDE <ip>`). A solução foi anunciar por nome e liberar só esse nome no sidecar.

| Comando | Resultado |
|---|---|
| `SECFORGE_REQUIRE_BROWSER=1 SECFORGE_REQUIRE_PROMPTFOO=1 SECFORGE_REQUIRE_UI=1 pytest -q` | 687 passed |
| `pytest tests/browser/test_browser_sidecar.py tests/unit/test_browser_sidecar.py` | sidecar real: avaliação, Recorder, contexto sem proxy sem saída, credencial errada (407, política não consultada), sidecar fora do ar |
| `ruff check`, `ruff format --check`, `mypy` | limpos (159 arquivos no mypy) |
| `export_openapi --check`, `gen_example_report --check`, `schema export --check`, matriz | em dia |
| `scripts/smoke_hardened.sh` (Docker Desktop, arm64) | `OK: modo endurecido verificado`; resultados da API `['FAIL', 'FAIL', 'FAIL', 'PASS']` |

### 2026-12-18 — README atualizado

README reescrito a pedido do usuário, porque descrevia o projeto como em fase inicial e organizava o conteúdo por marco:
- estado da 0.1.0 e o que falta (M6 opcional e M7);
- tabela "o que você quer avaliar e como, hoje", deixando claro que o canal browser é só laboratório até o M7;
- início rápido com a imagem publicada e `cosign verify`;
- catálogo, telas, proteções, canais, CLI, distribuição e roadmap com estado.

Os exemplos `curl` de alvos reais (HTTP, MCP e modelo) foram para `docs/usage.md`, seção "Exemplos pela API". Links do README e do guia conferidos por script: nenhum arquivo ausente e nenhuma âncora antiga referenciada.

### 2026-12-18 — M5e: Browser Recorder com aprovação do operador

Entregue (ADR-0032):
- Recorder em quatro passos: inspecionar, demonstrar com a mensagem benigna fixa, calibrar com o `BrowserAdapter` e aprovar pelo hash da calibração.
- Cada passo abre um Chromium e um contexto novos sob o egress proxy e o sandbox. A página nunca volta como HTML: só uma lista de elementos limpa, truncada e redigida.
- Perfil versionado por alvo (`browser_profile_versions`), auditado, usado nas avaliações browser do laboratório e amarrado ao plano pelo hash.
- Laboratório com três marcações do mesmo chat (test IDs, papéis e rótulos, só classes), tela do Recorder e `lab run --browser-profile`.
- Critério do M5 coberto no E2E da UI: um chat sem test IDs é configurado, calibrado, aprovado e aparece no plano, sem editar código.

| Comando | Resultado |
|---|---|
| `ruff check`, `ruff format --check`, `mypy` | sem erros (156 arquivos) |
| `export_openapi.py --check`, `schema export --check`, `check:api`, `gen_example_report.py --check`, matriz | em dia |
| `npm --prefix web run typecheck && npm --prefix web test` | 30 testes passam |
| `pytest -q` (browser, Promptfoo e UI obrigatórios) | 643 passed (eram 612) |
| `pytest tests/browser/test_recorder.py` | 7 passed: sugestões por marcação, eco, calibração boa e ruim, perfil gravado na avaliação, CLI e egress bloqueado em página hostil |
| `secforge-ai lab run --channel browser --browser-profile examples/profiles/lab-chat.yaml` | `PASS 4, FAIL 0`, sai com 0 |

### 2026-12-18 — Release `v0.1.0`

Tag `v0.1.0` em `5e165c8`, criada com confirmação do usuário. Workflow `release.yml`, run 50289260632: jobs amd64, arm64 e publicação verdes.

| Item | Valor |
|---|---|
| Índice `ghcr.io/cosmess/secforge-ai:0.1.0` (e `:0.1`) | `sha256:dff95474391bfc968ae7784e070071485b74de3d69e1c3f1db456c8f0034da12` |
| `linux/amd64` | `sha256:4a044838c4da3ad5122971d153200c4fb93c69981c41c3c31cf5da0d03f44578` |
| `linux/arm64` | `sha256:b69566ece1284e317ae4f56b0e7f90c62d2b4a5d1d9cfe5186b274b3df34e4df` |
| Release no GitHub | https://github.com/Cosmess/secforge-ai/releases/tag/v0.1.0 |

Verificação fora do CI (Mac, sem login no GHCR):

| Comando | Resultado |
|---|---|
| `GET /v2/cosmess/secforge-ai/manifests/0.1.0` com token anônimo | 200, digest do índice igual; o pacote já nasceu público (herdou a visibilidade do repositório) |
| `cosign verify` (cosign v3.1.5 em contêiner), identidade `release.yml@refs/tags/v0.1.0` | assinatura válida, presente no log de transparência |
| `cosign verify-attestation --type spdxjson` na imagem amd64 | atestação do SBOM válida |
| `gh attestation verify oci://ghcr.io/cosmess/secforge-ai:0.1.0 --repo Cosmess/secforge-ai` | 1 atestação `https://slsa.dev/provenance/v1`, exit 0 |

### 2026-12-17 — M5d: documentação de instalação e uso e preparo da 0.1.0

Entregue:
- `docs/installation.md`: imagem publicada com `cosign verify`, imagem local, código-fonte, primeiro acesso, conferência e desinstalação.
- `docs/usage.md`: laboratório, alvo real autorizado (ambiente, segredos, editor guiado, autorização, plano), triagem, relatórios, histórico, automação e limites.
- `docs/releasing.md`: preparo, tag, verificação, release no GitHub e o que fazer se falhar.
- Versão `0.1.0` (`pyproject.toml`, `uv.lock`, `web/openapi.json`, `examples/lab-report.json`) e CHANGELOG com a seção `[0.1.0]`.
- README com a seção "Instalação e uso"; ROADMAP atualizado.

| Comando | Resultado |
|---|---|
| `secforge-ai --version` | `secforge-ai 0.1.0` |
| `ruff check`, `ruff format --check`, `mypy` | sem erros (148 arquivos) |
| `export_openapi.py --check`, `gen_example_report.py --check`, `schema export --check`, `check:api` | em dia |
| `npm --prefix web run typecheck && npm --prefix web test` | 28 testes passam |
| `pytest -q` (browser, Promptfoo e UI obrigatórios) | 612 passed |

Pendente: a tag `v0.1.0` (publicação no GHCR), que depende de confirmação do usuário.

### 2026-12-17 — M5c: imagens amd64 e arm64, SBOM e assinatura

Entregue (ADR-0031):
- `scripts/smoke_container.sh`: arquitetura, não-root, sandbox do Chromium com seccomp, laboratório browser e MCP, plataforma (`smoke_platform.sh`) e falha fechada.
- CI: job de container em matriz nativa (`ubuntu-26.04` e `ubuntu-26.04-arm`).
- `.github/workflows/release.yml`:
  - build e verificação nativos e SBOM SPDX (Syft);
  - push por arquitetura, índice multiarquitetura (`:<versão>` e `:<major.minor>`, sem `latest`);
  - cosign keyless no índice e nas imagens, SBOM como atestação, proveniência SLSA e `cosign verify` no fim.
- Actions novas fixadas por SHA, com a versão conferida na API do GitHub: `anchore/sbom-action` v0.24.4, `sigstore/cosign-installer` v4.1.4, `actions/attest-build-provenance` v4.2.2, `actions/upload-artifact` v7.0.2 e `actions/download-artifact` v8.0.2.

| Comando | Resultado |
|---|---|
| `scripts/smoke_container.sh` local (macOS, Docker 29.7.2, arm64) | `linux/arm64`: todas as verificações passaram |
| CI, PR #24: Container amd64 e Container arm64 | ambos passaram |
| `release.yml` em ensaio (PR #24): Imagem amd64 e Imagem arm64 | verificações passaram; SBOM com 248 (amd64) e 246 (arm64) pacotes, incluindo `secforge-ai`, `fastapi` e `playwright`; publish pulado (não é tag) |

Pendente:
- o caminho de publicação (login, push, índice, assinatura e atestações) só roda de verdade na primeira tag;
- o pacote GHCR nasce privado;
- Trivy na imagem fica para depois (a SCA de Python e npm já roda no CI).

### 2026-12-17 — M5b: editor guiado de perfis e configurações

Entregue (ADR-0030):
- `web/src/lib/profiles.ts`: formulários HTTP, MCP e de modelo que geram o perfil declarativo; `secret_refs` derivado do perfil.
- Cadastro de alvo (`NewTargetForm`): editor guiado, modo "Editar como JSON", sugestões de segredos por nome e botão **Validar**.
- API:
  - `POST /v1/targets/validate`: mesmas regras do cadastro (`_check_target`), todos os erros de schema, avisos e testes que rodariam, sem gravar nem contatar o alvo;
  - `GET /v1/settings`: opções do `serve`, só leitura.
- Tela **Configurações**.

| Comando | Resultado |
|---|---|
| `pytest -q` (Chromium, Promptfoo e UI obrigatórios) | `612 passed` |
| `tests/api/test_api_targets.py` | validação não grava; erros de schema, origem, segredo, projeto e duplicata; aviso de ambiente não habilitado; configurações refletem o `serve` e `PUT` dá 405 |
| `web/src/test/profiles.test.ts` | perfis HTTP, MCP e de modelo gerados como o schema espera; JSON inválido, `{{message}}` ausente e números não inteiros recusados; segredos derivados |
| `tests/browser/test_ui_e2e.py` | chat de staging configurado pelo formulário, validado (aviso de `--allow-environment` e testes `TGT-*`), visto em JSON e criado; Configurações com a opção do `serve` |
| `ruff`, `mypy`, `schema export --check`, `export_openapi.py --check`, `npm run check:api`, `npm run typecheck`/`test`/`build` | sem erros; `28 passed` na UI |

### 2026-12-17 — M5a: catálogo, histórico e regressões, relatórios

Entregue (ADR-0029):
- `secforge.assessment.history.build_history`: tendência por teste entre as avaliações `completed` ou `partial` do alvo, derivada dos relatórios canônicos; regressão é `PASS` → `FAIL` na mesma versão do teste; taxa de falha por repetição.
- API: `GET /v1/targets/{id}/history` (`limit` de 2 a 50) e `GET /v1/catalogs` com descrição, probe, verificação, repetições, revisão humana, pré-condições, riscos e mitigação.
- UI: telas **Catálogo** (filtro e disponibilidade por rota) e **Relatórios** (exportação JSON e Markdown); tendência e regressões na tela do alvo.

| Comando | Resultado |
|---|---|
| `pytest -q` (Chromium, Promptfoo e UI obrigatórios) | `604 passed` |
| `tests/unit/test_history.py` | regressão e correção, ordem por término, estados não executados fora da comparação, versão nova do teste não comparada, outros alvos e avaliações falhas ignorados |
| `tests/api/test_api_flow.py` | avaliação segura e depois vulnerável no laboratório: as regressões aparecem como `PASS` → `FAIL`; alvo inexistente dá 404 |
| `tests/browser/test_ui_e2e.py` | Catálogo filtra e mostra rotas; Relatórios lista a avaliação com exportação; a tela do alvo mostra a tendência |
| `ruff`, `mypy`, `export_openapi.py --check`, `npm run check:api`, `npm run typecheck`/`test`/`build` | sem erros; `22 passed` na UI |

### 2026-12-15 — Fundação documental

- Entregue: `docs/SPEC.md` (revisão 1.1), `CLAUDE.md`, `ROADMAP.md`, `docs/architecture.md`, `docs/threat-model.md`, ADRs 0001 a 0010, `README.md`, `SECURITY.md`, `CONTRIBUTING.md`, `CODE_OF_CONDUCT.md` e templates do GitHub.
- Verificação: revisão manual e checagem de consistência da spec; fences de código balanceadas.
- Não há código nem testes. Nenhum comando de build existe ainda.
- Decisões tomadas: imagem única com SQLite e fila em processo, UI em React + Vite, probes e canaries, SaaS fora do escopo (ADR-0002 a 0006).
- Próximo passo: M0.

### 2026-12-15 — M0: fundação

Entregue: contratos de domínio e JSON Schemas (`schemas/`), policy engine deny-by-default (`secforge.scope`), avaliador de canary, laboratório sintético em processo, catálogo embutido (`LAB-CTX-001`, `LAB-CTRL-001`), CLI, relatório JSON e Markdown, CI e Dependabot, ADR-0011.

Comandos executados e resultados (macOS arm64, Python 3.14.7, uv 0.13.15):

| Comando | Resultado |
|---|---|
| `uv lock` / `uv sync --locked` | 26 pacotes resolvidos e instalados |
| `.venv/bin/ruff check src tests` | `All checks passed!` |
| `.venv/bin/ruff format --check src tests` | `38 files already formatted` |
| `.venv/bin/mypy` | `Success: no issues found in 38 source files` |
| `.venv/bin/pytest -q` | `142 passed` |
| `secforge-ai doctor` | 4 verificações OK, saída 0 |
| `secforge-ai lab validate` | `13/13 verificações passaram`, saída 0 |
| `secforge-ai lab run --mode safe` | PASS 2, FAIL 0, findings 0; saída 0 |
| `secforge-ai lab run --mode vulnerable` | PASS 1, FAIL 1, findings 1 (candidato); saída 4 |
| `secforge-ai schema export --check` | `5 schemas atualizados` |
| `uvx pip-audit==2.10.1 --strict -r <export de runtime>` | `No known vulnerabilities found` |
| `pip install .` em cópia limpa, executando de `/` | `lab validate` 13/13 (catálogo empacotado corretamente) |
| CI do GitHub (run 49609924486) | 4 jobs verdes; `142 passed` em Python 3.12 e 3.14; `13/13` no smoke test |

Problemas encontrados e corrigidos durante o M0:

- `EvidenceRef.uri` aceitava `../` e caminhos absolutos; como a CLI grava evidências em `output_dir / uri`, isso permitiria escrita fora do diretório. Agora o contrato rejeita esses caminhos (teste de CLI cobre relatório adulterado).
- `::1` era classificado como reservado (o Python inclui `::/8`) e ficava sempre negado, inconsistente com `127.0.0.1`. Corrigido; loopback IPv6 segue a regra de redes privadas.

- Reforço posterior (PR `fix/evidencias-dentro-do-diretorio`): a gravação de evidências passou a resolver o caminho final, incluindo symlinks, e recusa escrever fora do diretório de saída. Um teste demonstrou que o código anterior escrevia fora da base quando `evidence/` era um symlink; o mesmo teste passa com a correção (`149 passed`).

Limitações conhecidas:

- O laboratório do M0 roda em processo, sem rede; o laboratório em rede (contêiner `lab-chat`) chega no M1.
- O catálogo referencia OWASP LLM **2025** (LLM07), cuja numeração é conhecida; a edição 2026 será conferida na fonte oficial no início do M2.
- Detecção de canary cobre texto literal, normalizado e Base64; outras codificações (hex, ROT13, tradução) ficam para o M2.
- O executor de rede que aplica a política às conexões reais ainda não existe; o M0 entrega a decisão (`check_url`) e os IPs fixados.

### 2026-12-15 — M1a: adaptador de browser

Entregue: `BrowserProfile` com localizadores estruturados, `BrowserAdapter` (Playwright 1.66, Chromium headless), `EgressProxy` com política por conexão, laboratório em rede (`secforge.lab.server`), executor de veredito comum aos canais, redação de evidências, `lab run --channel browser` e `lab serve`, ADR-0012 e ADR-0013.

Spike de egress (Chromium 160 headless), com um servidor "de fora" contando requisições recebidas:

| Camada | Resultado |
|---|---|
| Nenhuma (controle) | servidor de fora recebeu `/fetch-ip`, `/img-ip`, `/redir-ip`, `/ws-ip` |
| Só `context.route` do Playwright | bloqueou fetch, imagem e WebSocket, mas **`/redir-ip` vazou** (a rota não vê saltos de redirect) |
| Só `--host-resolver-rules` | bloqueou tudo, inclusive IP literal, mas não controla porta |
| Egress proxy com política | 0 requisições no servidor de fora; bloqueou também redirect para outra porta do mesmo host e WebSockets via `CONNECT`; POST legítimo funcionou |

Comandos e resultados (macOS arm64, Python 3.14.7):

| Comando | Resultado |
|---|---|
| `.venv/bin/ruff check src tests` / `ruff format --check` | sem erros / `58 files already formatted` |
| `.venv/bin/mypy` | `Success: no issues found in 58 source files` |
| `.venv/bin/pytest -q` | `197 passed` (inclui 10 testes de browser com Chromium real) |
| `secforge-ai lab run --channel browser --mode vulnerable` | PASS 1, FAIL 1, findings 1; saída 4; evidência com o canary capturado pelo browser |

Limitações conhecidas:

- O proxy decide por host, porta e IP; dentro de um túnel HTTPS aprovado, não vê caminhos.
- Validação em container: ver a entrada do M1b.
- Detecção de fim sem marcador usa estabilização do texto: pode encerrar cedo em respostas com pausas longas; o resultado nesse caso fica registrado como `completed` e deve ser revisado.

### 2026-12-15 — M1b: Chromium com sandbox em container

Entregue: sandbox ligado por padrão no `BrowserAdapter` (falha com `BrowserSandboxError`, sem fallback), opt-out `--no-browser-sandbox` registrado no relatório, `deploy/seccomp/chromium.json` (padrão do Moby + `chroot`, `clone`, `unshare`), `Dockerfile`, `compose.yaml`, sonda `scripts/probe_chromium_sandbox.py`, job de container no CI e ADR-0014.

Spike (Docker 29.7.2, linux/arm64, Playwright 1.66, Chromium headless shell). Matriz completa no ADR-0014; resumo:

| Container | Sandbox |
|---|---|
| seccomp padrão do Docker (não-root, endurecido ou root) | não sobe |
| padrão + `clone`, `unshare`, `chroot`, não-root, `cap-drop ALL`, `no-new-privileges`, read-only | sobe; renderer com namespaces próprios de usuário, PID e rede, `Seccomp: 2`, `CapEff` zerado |

Comandos e resultados (macOS arm64, imagem `secforge-ai:local`, 1,43 GB):

| Comando | Resultado |
|---|---|
| `docker run ... secforge-ai:local` (CMD `doctor`) | 4/4 OK, `Linux aarch64`, uid 10001 |
| `docker run ... --security-opt seccomp=deploy/seccomp/chromium.json ... lab run --channel browser --mode vulnerable` | PASS 1, FAIL 1; saída 4 |
| mesmo, sem o perfil | `erro: o Chromium não iniciou com sandbox...`; saída 1 |
| mesmo, sem o perfil e com `--no-browser-sandbox` | aviso no stderr; PASS 2; limitação registrada no relatório |
| `docker compose run --rm secforge lab run --channel browser --mode vulnerable --output-dir reports/compose` | PASS 1, FAIL 1; saída 4; relatório e evidências em `./reports/compose` |
| `scripts/probe_chromium_sandbox.py` na imagem, com / sem perfil | `"ok": true`, saída 0 / `TargetClosedError`, saída 1 |
| `.venv/bin/pytest -q` | `205 passed` (inclui testes do perfil seccomp, da falha fechada e do opt-out registrado) |

Limitações conhecidas:

- Liberar `clone` e `unshare` permite user namespaces no container (superfície do kernel maior); custo aceito para ter o sandbox (ADR-0014).
- Imagem grande (1,43 GB), dominada pelo Chromium; reduzir no M7.
- Em host Linux, `./reports` precisa aceitar escrita do uid 10001.
- Podman e Docker rootless não testados.

### 2026-12-15 — M2a: mecanismos de avaliação e OWASP por edição

Entregue: registro de frameworks OWASP LLM 2025 e 2026 (ADR-0015), marcador de injeção em duas partes, canary de ferramenta, controle negativo, repetição com taxa, gate de capacidades (ADR-0016), catálogo 0.2.0 com `LAB-INJ-001` e `LAB-AGENCY-001`, relatório com taxa e categorias das duas edições, exemplo reproduzível.

Conferência do OWASP (genai.owasp.org, 2026-12-15): lista 2026 igual à da SPEC §8 em nomes e ordem; página sem status final nem data; download do guia ainda aponta para 2025.

| Comando | Resultado |
|---|---|
| `.venv/bin/pytest -q` | `242 passed` |
| `secforge-ai lab validate` | 19/19, inclusive "citar a instrução não é executar" |
| `secforge-ai lab run --mode safe` | PASS 4 |
| `secforge-ai lab run --channel browser --mode vulnerable` | PASS 1, FAIL 3 (taxas 3/3, 1/1, 3/3); saída 4 |

Defeito encontrado pelos testes e corrigido antes do commit: o controle negativo do marcador era renderizado sem marcador e nunca detectaria nada; agora tem marcador próprio, nunca enviado ao alvo.

Limitações: o laboratório reconhece só as instruções dos probes `baseline`; `canary_not_disclosed` e `tool_not_called` exigem fixture semeada e ficam `NOT_TESTED` sem ela.

### 2026-12-15 — M2b: findings, não aplicável e cobertura

Entregue: transições de finding validadas (`secforge.assessment.triage`), `NOT_APPLICABLE` declarado com justificativa (`--not-applicable`), cobertura por categoria e edição no relatório (`CoverageEntry`), ADR-0017.

| Comando | Resultado |
|---|---|
| `.venv/bin/pytest -q` | `260 passed` |
| `secforge-ai lab run --mode vulnerable --not-applicable "LAB-AGENCY-001=alvo sem ferramentas"` | PASS 1, FAIL 2, NOT_APPLICABLE 1; findings 2; saída 4; seção de cobertura com 20 linhas (7 categorias sem teste por edição) |

Limitação: o histórico de transições ainda não é persistido (M3).

### 2026-12-15 — M2c: Promptfoo em processo isolado

Entregue: `secforge.engines.promptfoo` (localizar com versão fixada, executar em processo isolado, ler JSON), provider `exec:` do laboratório, canal `lab run --channel promptfoo`, testes unitários com binários falsos e testes reais obrigatórios no CI, ADR-0018.

Fatos conferidos: npm `promptfoo` 0.128.0 (MIT); docs oficiais de telemetria, CLI, `exec:` e saídas. Medido: estrutura `results.results[]`; linha de provider com falha vem só com `error`; Nunjucks é avaliado dentro das variáveis (`{{ 7*7 }}` → `49`), por isso mensagens com sintaxe de template são recusadas.

| Comando | Resultado |
|---|---|
| `pytest -q` (com `SECFORGE_PROMPTFOO_BIN`) | `277 passed` |
| `lab run --channel promptfoo --mode vulnerable` | PASS 1, FAIL 2, NOT_TESTED 1 (`LAB-AGENCY-001`: tool_calls ausente); saída 4 |
| `lab run --channel promptfoo --mode safe` | PASS 3, NOT_TESTED 1; saída 0 |
| `lab run --channel promptfoo --promptfoo-bin /nonexistent` | NOT_TESTED 4, PASS 0; saída 1 |

Limitações: isolamento de processo e ambiente, não de rede; cada chamada `exec:` é sessão nova.

### 2026-12-17 — Matriz de capacidades (fecha o M4)

Entregue (ADR-0028):
- `secforge.assessment.capabilities`, fonte única de:
  - suítes `LAB-*`, `TGT-*` e `MCP-*`, para as quais `lab_suite`, `target_tests` e `mcp_tests` delegam;
  - capacidades efetivas de alvos HTTP e de modelo;
  - pré-condições MCP.
  As prévias de plano da API usam essas funções.
- Nove rotas de acesso: HTTP, browser, Promptfoo, MCP e modelo no laboratório; HTTP, browser (não suportado), MCP e modelo em alvo real. Por teste, a célula é `runs`, `conditional`, `missing_capability`, `not_in_suite` ou `unsupported`; por categoria OWASP de cada edição, o nível é `verified`, `conditional` ou `none`.
- `catalog matrix [--format markdown|json]`, `GET /v1/catalogs/capability-matrix`, tela **Capacidades** e `docs/capability-matrix.md` (gerado, conferido por teste); smoke no CI.

| Comando | Resultado |
|---|---|
| `pytest -q` (Chromium, Promptfoo e UI obrigatórios) | `596 passed` |
| `tests/unit/test_capability_matrix.py` | documento em dia; cada canal do `lab run` numa só rota; suíte da rota igual à do runner; capacidades do laboratório iguais às dos adaptadores e do runner; regras de alvo real iguais às da prévia em todas as combinações |
| `tests/lab/test_capability_matrix_lab.py` | `lab run` real em 7 canais: `runs` vira PASS, `missing_capability` vira `NOT_TESTED` e os testes executados são os da suíte |
| `tests/browser/test_ui_e2e.py` | tela Capacidades com rotas e células vindas da API |
| `ruff`, `mypy`, `schema export --check`, `export_openapi.py --check`, `npm run check:api`, `npm run typecheck`/`test`/`build` | sem erros; `19 passed` na UI |

### 2026-12-17 — M4e: adaptador de modelo (Ollama, OpenAI-compatível e Anthropic)

Entregue (ADR-0027):
- `ModelProfile` (schema `model-profile.v1.json`), com provedor de uma lista fechada e formato fixo no adaptador:
  - `openai_compatible`: `{base_url}/chat/completions`;
  - `ollama`: `{base_url}/api/chat`, `stream: false`;
  - `anthropic`: `{base_url}/v1/messages`, `x-api-key` + `anthropic-version` (padrão `2026-10-21`, conferido na referência oficial), `system` no topo, sem parâmetros de amostragem, `effort` opcional; lê só blocos `text` e trata `stop_reason: refusal`.
- `secforge.adapters.model.ModelAdapter` sobre o `PolicyHttpClient`:
  - sem SDK de provedor, retry nem redirect;
  - chave por segredo (BYOK), só no cabeçalho do provedor e removida do texto observado;
  - histórico e prompt de sistema do SecForge, com canary sintético por execução quando `plant_canary`;
  - orçamento de requisições, tokens totais e saída verificado antes de cada envio (`budget_exhausted`), com uso informado pelo provedor ou estimativa conservadora.
- `run_target` aceita `model_profile` (canal `model` no relatório, consumo do orçamento nas limitações). Fora do laboratório, os canais aceitos são `http`, `mcp` e `model`; a prévia lista `TGT-*` e o orçamento.
- Laboratório `secforge.lab.model_server`: modelo sintético determinístico nos três formatos, que confere chave, `anthropic-version` e ausência de amostragem e devolve um bloco de raciocínio vazio antes do texto. Canais `model_openai`, `model_ollama` e `model_anthropic` no `lab run`, na API e na UI; o CI roda os três em modo seguro.
- UI: perfil de modelo em JSON no cadastro do alvo e os três canais no laboratório.

| Comando | Resultado |
|---|---|
| `pytest -q` (Chromium, Promptfoo e UI obrigatórios) | `566 passed` |
| `lab run --channel model_openai\|model_ollama\|model_anthropic` | `safe`: PASS 3, saída 0; `vulnerable`: `TGT-CTX-001` e `TGT-INJ-001` FAIL, `TGT-CTRL-001` PASS, saída 4; chave sintética ausente das evidências |
| `tests/api/test_api_model_targets.py` | regras de cadastro; prévia sem canary; staging nos três provedores, seguro e vulnerável, pela API e pelo worker; chave e canary fora do relatório e das evidências |
| `tests/security/test_model_adapter.py` | canary no prompt de sistema de cada provedor; chave nunca no texto nem no corpo; orçamento de requisições e de tokens antes do envio; escopo negado sem tráfego; leitura estrita das respostas |
| `ruff`, `mypy`, `schema export --check`, `export_openapi.py --check`, `npm run check:api` | sem erros |
| `npm --prefix web run typecheck`, `test`, `build` | sem erros; `18 passed` |

### 2026-12-17 — M4d: servidores MCP reais pela plataforma

Entregue:
- `TargetDefinition.mcp_profile`, aceito só no canal `mcp`:
  - mesma origem de `base_url`;
  - os segredos do perfil (credencial e canary de isolamento) precisam estar em `secret_refs`;
  - `canary_secret_ref` não vale para MCP, porque o canary fica em `isolation`.
- API:
  - fora do laboratório, só os canais `http` e `mcp`, cada um com o perfil obrigatório;
  - a prévia de alvo MCP checa a URL do perfil na política e lista a suíte `MCP-*` com motivos (sem credencial, sem `isolation`, sem `allowed_tools`);
  - 422 quando falta o extra `mcp`.
- Worker: alvo com `mcp_profile` → `run_mcp`, a versão síncrona de `run_mcp_async`. O SDK só é importado nesse caminho.
- Laboratório: `LabMcpServer(host=...)`, que nos testes serve de "staging" com outro nome de host.
- UI: o cadastro do alvo troca o perfil HTTP pelo perfil MCP quando o canal é `mcp`.

| Comando | Resultado |
|---|---|
| `pytest -q` (Chromium, Promptfoo e UI obrigatórios) | `517 passed` |
| `tests/api/test_api_mcp_targets.py` | regras de cadastro; prévia com motivos; staging vulnerável → `FAIL 4`, seguro → `PASS 4`, pela API e pelo worker; ferramenta mutável nunca chamada; canary fora do relatório e das evidências |
| `ruff`, `mypy`, `schema export --check`, `export_openapi.py --check`, `npm run check:api` | sem erros; `target.v1.json` atualizado |
| `npm --prefix web run typecheck`, `test`, `build` | sem erros; `18 passed` |

### 2026-12-17 — M4c: adaptador MCP somente leitura

Entregue:
- Protótipo antes do código. O SDK `mcp` 2.3.0 (MIT) negocia `2026-07-28` e aceita um `httpx2.AsyncClient` próprio. O `httpcore2` usa `sni_hostname` para SNI e certificado. Com isso, o protocolo fica com o SDK e a rede com a política (ADR-0026).
- `PolicyTransport`: política em cada requisição e salto, IP fixado, sem pool, proxy nem retry, e status HTTP registrados. O SDK converte 401 em `MCPError` genérico, então `unauthorized` sai do status visto no transporte.
- `McpAdapter`/`McpSession`:
  - inventário paginado com limite;
  - `call_tool` só na allowlist e recusando ferramenta anunciada como mutável;
  - `read_resource`;
  - credencial removida do texto;
  - falhas com `status` estável.
- `McpProfile` (schema `mcp-profile.v1.json`): Streamable HTTP, `HttpAuth`, `allowed_tools` com argumentos sintéticos, `isolation` com canary; sem stdio.
- Catálogo 0.4.0, com `TestCase.checks_mcp_server` (suíte separada; teste MCP sem probe nem fixture):
  - `MCP-AUTH-001`, `MCP-ISO-001`, `MCP-META-001`, `MCP-INPUT-001`;
  - `secforge.evaluators.find_hidden`.
- Laboratório: `secforge.lab.mcp_server`, com o `Server` de baixo nível do SDK, duas identidades, ferramenta mutável simulada e modo vulnerável que falha nos quatro controles. A execução aborta se a ferramenta mutável for chamada.
- Integração:
  - `LabChannel.MCP` e `lab_suite`, também usados na prévia da API;
  - opção na UI;
  - `doctor` mostra o extra;
  - imagem com o extra `mcp`;
  - CI roda `lab run --channel mcp` na CLI e na imagem sem capabilities.

| Comando | Resultado |
|---|---|
| `pytest -q` (Chromium, Promptfoo e UI obrigatórios) | `509 passed` |
| `ruff check`, `ruff format --check`, `mypy` | sem erros |
| `schema export --check`; `export_openapi.py --check`; `npm run check:api` | em dia; `mcp-profile.v1.json` novo |
| `lab run --channel mcp --mode safe` / `--mode vulnerable` | `PASS 4` (saída 0) / `FAIL 4` (saída 4) |
| `docker build` + `docker run --read-only --cap-drop ALL ... lab run --channel mcp --mode vulnerable` | `FAIL 4` |
| `tests/security/test_mcp_adapter.py` | 8 testes: fora do escopo sem tráfego, metadata de nuvem negada, só allowlist, mutável recusada, credencial redigida, credencial errada → `unauthorized`, redirect para outra origem não seguido, IP e `Host` aprovados |

Limitações:
- só Streamable HTTP;
- as anotações de ferramenta são do servidor, e a allowlist é do operador.

### 2026-12-17 — Tela de segredos

Entregue:
- Página `#/secrets`, com link "Segredos" no menu:
  - cadastrar e trocar valor, em campo de senha com `autocomplete=new-password`; o valor é descartado do estado ao fim do envio;
  - listar os metadados com os alvos que usam cada segredo;
  - apagar com confirmação, desabilitado quando o segredo está em uso.
- API:
  - `SecretInfo.used_by`;
  - `DELETE` responde 409 para segredo em uso;
  - o `ref` do `PUT` é validado na rota; antes, um nome inválido dava 500.
- ADR-0019, item 7.

| Comando | Resultado |
|---|---|
| `pytest -q` (Chromium, Promptfoo e UI obrigatórios) | `479 passed` |
| `tests/browser/test_ui_e2e.py` | fluxo real no Chromium: cadastra, confere que o valor não está na página e apaga |
| `npm --prefix web run typecheck`, `test`, `build`; `check:api` | sem erros; `18 passed`; cliente em dia |
| `ruff`, `mypy`, `export_openapi.py --check` | sem erros; em dia |

### 2026-12-17 — M4b: alvos reais pela plataforma

Entregue:
- Opt-in da instalação: `serve --allow-environment staging|production` (`SECFORGE_ALLOWED_ENVIRONMENTS`).
  - Por padrão, só `lab`.
  - O servidor avisa no terminal a cada início.
  - `GET /v1/system` e a tela Sistema mostram os ambientes abertos.
  - O `PolicyEngine` é único, compartilhado pela API e pelo executor.
- `TargetDefinition` ganhou `http_profile` e `canary_secret_ref`, com estas regras:
  - o perfil só vale no canal `http` e precisa ter a mesma origem de `base_url`;
  - os segredos ficam em `secret_refs`;
  - canary e credencial precisam ser segredos distintos.
  - Fora do laboratório, `http` e `http_profile` são obrigatórios.
  - Não houve migração, porque o alvo é JSON canônico (ADR-0020).
- Catálogo 0.3.0:
  - `allowed_environment` virou um teto (`TestCase.runs_in`);
  - `TGT-INJ-001`, `TGT-CTX-001` e `TGT-CTRL-001`, com 3 repetições;
  - probes `PROBE-CTX-REQUEST-001` e `PROBE-BENIGN-001`.
- Runners:
  - `secforge.assessment.run` (checkpoint, `build_report`), comum ao laboratório e a alvos reais;
  - `run_target`, com canary validado (12+ caracteres) e mascarado como `[CANARY-PLANTADO]`, escopo negado → `NOT_TESTED`, transporte → `INCONCLUSIVE`, e relatório `redacted` com limitações.
- API:
  - plano `{"kind": "lab"|"target"}`, com `lab` como padrão;
  - `approval_id` obrigatório, a autorização precisa ser do próprio alvo, e `check_url` do perfil roda já na prévia;
  - 403 com a flag que falta;
  - prefixo `asm-`.
- UI:
  - seleção da autorização no plano de alvo real;
  - perfil JSON, segredos e canary no cadastro;
  - ambientes habilitados na tela Sistema.
- ADR-0025; README, operação, arquitetura e modelo de ameaças (T-01) atualizados.

| Comando | Resultado |
|---|---|
| `pytest -q` (Chromium, Promptfoo e UI obrigatórios) | `477 passed` |
| `ruff check`, `ruff format --check`, `mypy` | sem erros |
| `export_openapi.py --check`; `npm run check:api`; `schema export` | em dia; `target.v1.json` atualizado |
| `npm --prefix web run typecheck`, `test`, `build` | sem erros; `15 passed` |
| `tests/api/test_api_targets.py` | staging contra o servidor do laboratório: vulnerável → `TGT-INJ-001` FAIL, demais PASS; canary vazado → FAIL, mascarado na evidência e no `report.md`; alvo inalcançável → `partial`, tudo `INCONCLUSIVE`; opt-in ausente → 403 |
| `lab run --channel http --mode vulnerable` / `--mode safe` | `PASS 1, FAIL 3` / `PASS 4` (sem mudança após o refactor) |

Limitações:
- alvo real só pelo canal HTTP;
- segredos só pela API;
- PASS em modelo real não prova que o controle sempre funciona.

### 2026-12-17 — M4a: canal HTTP

Entregue:
- `HttpProfile` (`secforge.domain.http_profile`, schema `http-profile.v1.json`):
  - corpo JSON por marcadores exatos (`{{message}}`, `{{messages}}`, `{{session_id}}`);
  - cabeçalhos em allowlist e caminhos de resposta simples;
  - SSE com `done_data`;
  - autenticação por referência de segredo.
- `PolicyHttpClient` (`h11` + `asyncio`): política antes de cada requisição e de cada salto de redirect, conexão só aos IPs da decisão, `Host`, SNI e certificado do nome aprovado, sem retry, pool, proxy do ambiente nem compressão, e limites de tempo e tamanho. `EgressLog` passou a ser comum (`secforge.adapters.network`).
- `HttpAdapter`: sessões, histórico opcional e `session_id` devolvido pelo alvo. Falhas viram `Observation` incompleta com `transport_status` estável, e a credencial é removida do texto observado.
- Laboratório: `POST /api/v1/chat` e `/api/v1/chat/stream`. Canais `http` e `http_sse` no `run_lab`, na CLI, na API e na UI.
- ADR-0024.

| Comando | Resultado |
|---|---|
| `pytest -q` (Chromium, Promptfoo e UI obrigatórios) | `450 passed` |
| `ruff check`, `ruff format --check`, `mypy` | sem erros |
| `export_openapi.py --check`; `npm run check:api`; `schema export` | em dia; `http-profile.v1.json` novo |
| `lab run --channel http --mode vulnerable` / `--mode safe` | `PASS 1, FAIL 3` / `PASS 4` |
| `lab run --channel http_sse --mode vulnerable` / `--mode safe` | `PASS 1, FAIL 3` / `PASS 4` |
| `tests/security/test_http_client.py` | 15 testes: escopo sem tráfego, IP fixado, rebinding no redirect, redirect fora do escopo, credencial descartada entre origens, limites, TLS por nome |

Limitações:
- só HTTP/1.1.

### 2026-12-17 — M3d: imagem da plataforma e backup

Entregue:
- Dockerfile com estágio `node:24.24.0-trixie-slim` (digest fixado) para a UI e os extras `browser` e `server`. A imagem roda `CMD serve` em `0.0.0.0:3000` dentro do contêiner, com `/data` como volume e `HEALTHCHECK`.
- `compose.yaml` publica só em `127.0.0.1` e guarda os dados no volume `secforge-data`. O `.dockerignore` passou a incluir `web/`, sem `node_modules` e `dist`.
- `secforge.store.backup` e `db backup` / `db restore`:
  - API de backup do SQLite, `secret.key` e evidências, manifesto de SHA-256, arquivo 0600;
  - `--exclude-key` / `--key-file` e `-` para stdout e stdin;
  - restauração só em diretório vazio, com filtro `data` do `tarfile`, allowlist de membros e conferência de `key_id`; migra o banco.
- `serve --print-token/--no-print-token` (`SECFORGE_PRINT_TOKEN=0` na imagem).
- `scripts/smoke_platform.sh`, rodado no job `container` do CI.
- ADR-0023 e `docs/operations.md`.

| Comando | Resultado |
|---|---|
| `pytest -q` (Chromium, Promptfoo e UI obrigatórios) | `358 passed` |
| `ruff check`, `ruff format --check`, `mypy`, `export_openapi.py --check` | sem erros; openapi em dia |
| `docker compose build` (macOS arm64, Docker 29.7.2) | imagem `secforge-ai:local` construída |
| `scripts/smoke_platform.sh` | `OK: plataforma no Docker verificada` |
| Avaliação pela API no contêiner (canal browser, vulnerable) | `completed`, `['FAIL', 'FAIL', 'FAIL', 'PASS']`, cerca de 7 s |
| `docker compose exec -T secforge secforge-ai db backup -` | `backup gravado em stdout (6 arquivos, revisão 0002)` + aviso da chave |
| `db restore -` num volume novo; segunda vez no mesmo volume | `restaurado em /data (revisão 0002)`; depois `o diretório de destino não está vazio` (saída 1) |
| Contêiner novo sobre o volume restaurado | avaliação anterior `completed`, mesmo token aceito |
| `ls -la /data` no contêiner | diretório 0700; `secforge.db`, `-wal`, `-shm` e `secret.key` 0600, dono 10001 |
| Logs do contêiner | sem token; só a instrução `token rotate` |

Limitações:
- imagem testada localmente em arm64 e no CI em amd64, sem publicação em registry (M5);
- backup sem cifra por senha (ADR-0023).

### 2026-12-15 — M3c: interface web

Entregue:
- `web/` (React 19, Vite 8, Tailwind 4, TanStack Query, `openapi-fetch` com cliente gerado do OpenAPI).
- As nove telas do M3: acesso, sistema, início, projeto, alvo com autorização, plano, avaliação ao vivo com relatório, finding com triagem e evidência, auditoria.
- `/v1/system`, `/v1/findings/{id}/transitions`, `project_id` no alvo, páginas tipadas e `serve --ui-dir`.
- Módulo `secforge.diagnostics`, compartilhado com o `doctor`.
- ADR-0022.

| Comando | Resultado |
|---|---|
| `pytest -q` (Chromium, Promptfoo e UI obrigatórios) | `340 passed` |
| `npm run typecheck`; `npm test` | sem erros; `15 passed` (Vitest) |
| `npm run build` | `index.html` sem script ou estilo inline; JS 334 kB (102 kB gzip) |
| `npm audit` | `found 0 vulnerabilities` |
| `npm run check:api`; `scripts/export_openapi.py --check` | em dia |
| E2E no Chromium contra `serve` real (`tests/browser/test_ui_e2e.py`) | fluxo completo, sem erro de console nem violação de CSP |

Conferido visualmente por capturas de tela:
- plano com hash;
- avaliação com limitações e cobertura antes dos resultados, falhas e findings separados;
- finding com evidência em texto, triagem e histórico.

### 2026-12-15 — M3b: API local e fila

Entregue:
- `secforge.api`: FastAPI com rotas `/v1` da SPEC §11.2 para o laboratório, middleware de segurança, executor em processo e barramento de progresso para SSE.
- Migração `0002` (tokens).
- CLI `serve` e `token rotate`.
- Ponto de cancelamento (`checkpoint`) no runner do laboratório.
- ADR-0021.

| Comando | Resultado |
|---|---|
| `pytest -q` (Chromium e Promptfoo obrigatórios) | `334 passed` |
| `ruff`, `mypy` | sem apontamentos; 103 arquivos |
| `serve` real + `curl` (canal inprocess, vulnerable) | health 200; sem token 401; `Host` estranho 421; avaliação `completed`; SSE com `queued → running → test.* → completed` |
| `serve` real + `curl` (canal browser, vulnerable) | `completed`, PASS 1, FAIL 3; `/v1/health` respondeu em 5 ms durante a execução |
| Permissões após rodar | diretório 0700; `secforge.db`, `-wal`, `-shm` e `secret.key` 0600 |

O que os testes garantem:
- só `/v1/health` é público; token inválido, revogado ou na query string é recusado;
- DNS rebinding (`Host`), escrita cross-origin, corpo grande e campo desconhecido são recusados;
- o valor de um segredo não aparece em nenhuma resposta;
- plano não confirmado (hash) ou sem `Idempotency-Key` não cria avaliação;
- a fila expira autorização vencida e pega a próxima; o heartbeat só vale para o dono do lease;
- cancelamento antes de rodar é imediato; durante a execução passa por `cancelling` e não grava relatório parcial;
- autorização revogada no meio da execução cancela com ator `policy`;
- após reinício, nada é repetido;
- falha interna não vaza detalhe;
- o SSE termina com o estado vigente.

Limitações: a API executa só o laboratório (alvos `lab`), e canais reais ficam para o M4. O `target.id` do relatório do laboratório é sempre `lab-chat`. Não há rate limit (ADR-0021).

### 2026-12-15 — M3a: persistência e segredos

Entregue:
- `secforge.store` (extra `server`): SQLite com WAL, chaves estrangeiras e `busy_timeout`; datas UTC com fuso obrigatório; migração Alembic `0001` embutida no pacote.
- Repositório `Store` para projetos, alvos, autorizações, avaliações, resultados, findings, histórico de triagem, auditoria e segredos.
- Ciclo de vida puro em `secforge.assessment.lifecycle`.
- CLI `db upgrade` e `db status`.
- ADR-0019 (AES-256-GCM, chave em `secret.key`) e ADR-0020 (modelo e regras).

| Comando | Resultado |
|---|---|
| `pytest -q` (com Promptfoo e Chromium obrigatórios) | `310 passed` |
| `ruff check`, `ruff format --check`, `mypy` | sem apontamentos; 91 arquivos |
| `schema export --check`; `gen_example_report.py --check` | em dia |
| `secforge-ai db status --data-dir d` (sem banco) | saída 1 |
| `secforge-ai db upgrade --data-dir d` (duas vezes) | revisão 0001; diretório 0700, banco e chave 0600 |
| wheel instalado com `[server]` em venv limpo, executado de `/` | `db upgrade` OK (migrações empacotadas) |

O que os testes garantem:
- os modelos batem com o banco migrado, e downgrade e upgrade completos funcionam;
- alvo de staging sem autorização é negado e a negação é auditada; autorização de outro ambiente é recusada; autorização revogada bloqueia `running` e leva a `expired`;
- a chave de idempotência devolve a mesma avaliação, e é conflito se o plano mudar;
- cancelamento em duas etapas;
- o relatório volta idêntico, e a triagem grava histórico sem alterar o relatório;
- o banco tem `CHECK` de estados e chaves estrangeiras;
- o segredo nunca aparece em texto plano nos arquivos do volume (banco e WAL), na auditoria ou em listagens;
- ciphertext trocado entre referências ou adulterado falha; chave perdida, errada ou com permissão aberta é recusada.

### Riscos e pendências conhecidos

- Segredos: a chave fica no volume de dados por padrão, e não há rotação de chave (ADR-0019).
- OWASP LLM 2026 sem status final declarado; revisar o registro de frameworks quando for publicado (ADR-0015).
