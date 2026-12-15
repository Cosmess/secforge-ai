# Progresso

Registro do estado real e ponto de retomada entre sessões. Só entra aqui o que foi verificado, com comandos e saídas. Funcionalidade não listada como concluída não está implementada.

## Ponto de retomada

> Atualize esta seção ao final de cada entrega. Um agente novo deve começar por ela.

**Última atualização:** 2026-12-15

**Onde paramos:** M0 concluído e mergeado em `main` (PR #2). CI verde no GitHub: lint, tipos, 142 testes em Python 3.12 e 3.14, smoke test da CLI, pip-audit e gitleaks.

**Próximo passo:** M1 (browser) em `feat/m1-browser`. Começar pelo spike do Chromium em container (sandbox, seccomp, egress) com ADR próprio, conforme `ROADMAP.md`. O executor de rede do M1 deve usar `PolicyEngine.check_url` a cada navegação, redirect e subrequest, e conectar apenas aos IPs devolvidos em `Decision.resolved_ips`.

**Estado do git:** remoto `https://github.com/Cosmess/secforge-ai`. PR #1 (documentação) e PR #2 (M0) mergeadas. O usuário autorizou o agente a abrir e mergear PRs; só mergear com CI verde.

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
- `node` e `npm` em `/opt/homebrew/bin`; Docker 29.x disponível.
- `uv` não está instalado globalmente. Ferramentas do projeto: usar `.venv/bin/<ferramenta>` (ruff, mypy, pytest, secforge-ai). Para `uv lock`/`uv sync`, criar um venv descartável e `pip install uv==0.13.15` nele (o CI usa a mesma versão).
- A proposta original (v1.0) não foi versionada; `docs/SPEC.md` (1.1) é a única fonte de requisitos e lista as mudanças em relação à 1.0.

## Milestones

| Marco | Estado | Observação |
|---|---|---|
| Fundação documental | Concluída | Documentos, ADRs e arquivos de comunidade; sem código |
| M0 — Fundação | Concluído | PR #2; CI verde |
| M1 — Browser | Não iniciado | |
| M2 — Evaluation | Não iniciado | |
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

### Riscos e pendências conhecidos

- Sandbox do Chromium em container e egress proxy exigem spike antes do M1.
- Armazenamento de segredos na instalação local precisa de ADR antes do M3.
- Numeração do OWASP LLM 2026 não conferida na fonte oficial; fazer no início do M2.
