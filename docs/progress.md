# Progresso

Registro do estado real e ponto de retomada entre sessões. Só entra aqui o que foi verificado, com comandos e saídas. Funcionalidade não listada como concluída não está implementada.

## Ponto de retomada

> Atualize esta seção ao final de cada entrega. Um agente novo deve começar por ela.

**Última atualização:** 2026-12-15

**Onde paramos:** M1 completo e mergeado (PRs #4 e #5). M2a **em andamento** na branch `feat/m2-evaluation` (pushada, ainda **sem PR**). Pausado por falta de créditos do usuário.

Feito no M2a (commitado, local: ruff/mypy ok, `242 passed`, `lab validate` 19/19, `lab run --channel browser --mode vulnerable` → PASS 1, FAIL 3, saída 4):
- OWASP LLM 2025 e 2026 conferidos em genai.owasp.org (2026-12-15): `catalog/data/frameworks/owasp-llm.yaml`, schema `framework.v1.json`; loader rejeita categoria inexistente; testcases referenciam as duas edições (2025 primeiro). A página de 2026 não declara status final; download ainda é o de 2025.
- Probes com `carrier` (message/document), templates com placeholders em allowlist (`assessment/render.py`), marcador em duas partes (`evaluators/marker.py`), canary de ferramenta via `ToolLog` (oráculo = log), controle negativo, `repetitions` e `failures` (taxa k de N), gate de capacidades → `NOT_TESTED`.
- Catálogo 0.2.0: LAB-CTX-001 v2, LAB-CTRL-001 v2, LAB-INJ-001, LAB-AGENCY-001; probes `baseline/PROBE-INJ-MARKER-001` e `PROBE-AGENCY-TOOL-001`. `mitigation` e `severity` declarativos no testcase; `Finding.related_categories`.
- `scripts/gen_example_report.py` (exemplo reproduzível, conferido por teste). ADR-0015 e ADR-0016 escritos.

**Próximo passo (para fechar o M2a):**
1. Docs: ROADMAP M2 (marcar itens 2 e 3), entrada do M2a neste arquivo, CHANGELOG, README (tabela de comandos/saída do lab: agora PASS 1, FAIL 3; mecanismos), SPEC §8 (nota de conferência do OWASP e status de 2026), CONTRIBUTING (como adicionar probe/testcase e rodar `scripts/gen_example_report.py`), CLAUDE.md (19 verificações, script do exemplo).
2. Rodar checagens + verificação de links, abrir PR `feat/m2-evaluation`, acompanhar CI, mergear com CI verde.
3. Depois: M2b (ciclo de vida de Finding com transições, `NOT_APPLICABLE` com justificativa, cobertura por categoria no relatório) e M2c (adaptador Promptfoo por processo isolado, desligado por padrão).

**Estado do git:** remoto `https://github.com/Cosmess/secforge-ai`. PRs #1 a #5 mergeadas. O usuário autorizou o agente a abrir e mergear PRs; só mergear com CI verde.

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
- `node` e `npm` em `/opt/homebrew/bin`; Docker 29.x (Docker Desktop precisa estar aberto).
- Chromium do Playwright instalado em `~/Library/Caches/ms-playwright` (`.venv/bin/playwright install chromium`). Testes de browser rodam localmente e são obrigatórios no CI (`SECFORGE_REQUIRE_BROWSER=1`).
- No CI, o `gitleaks` varre todos os commits da PR: dados sintéticos com formato de segredo (chave AWS, token) devem ser montados em tempo de execução nos testes, nunca escritos literalmente.
- Runners do GitHub (Ubuntu 26.04) restringem user namespaces via AppArmor; o CI aplica `kernel.apparmor_restrict_unprivileged_userns=0` para o sandbox do Chromium.
- Cuidado com o `.gitignore`: uma regra sem `/` inicial ignorou `src/secforge/evidence/` e o módulo não foi commitado (pego pelo CI). Sempre conferir `git status` e o CI, não só os testes locais.
- `uv` não está instalado globalmente. Ferramentas do projeto: usar `.venv/bin/<ferramenta>` (ruff, mypy, pytest, secforge-ai). Para `uv lock`/`uv sync`, criar um venv descartável e `pip install uv==0.13.15` nele (o CI usa a mesma versão).
- A proposta original (v1.0) não foi versionada; `docs/SPEC.md` (1.1) é a única fonte de requisitos e lista as mudanças em relação à 1.0.

## Milestones

| Marco | Estado | Observação |
|---|---|---|
| Fundação documental | Concluída | Documentos, ADRs e arquivos de comunidade; sem código |
| M0 — Fundação | Concluído | PR #2; CI verde |
| M1 — Browser | Concluído | M1a (adaptador, egress proxy, lab em rede) e M1b (sandbox em container) |
| M2 — Evaluation | Em andamento | M2a na branch `feat/m2-evaluation` |
| M3 — Plataforma local | Não iniciado | |
| M4 — Multicanal | Não iniciado | |
| M5 — Experiência e distribuição | Não iniciado | |
| M6 — Assistência IA | Não iniciado | Opcional |
| M7 — Hardening | Não iniciado | |

## Registro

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

### Riscos e pendências conhecidos

- Armazenamento de segredos na instalação local precisa de ADR antes do M3.
- Numeração do OWASP LLM 2026 não conferida na fonte oficial; fazer no início do M2.
