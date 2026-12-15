# Progresso

Registro do estado real e ponto de retomada entre sessões. Só entra aqui o que foi verificado, com comandos e saídas. Funcionalidade não listada como concluída não está implementada.

## Ponto de retomada

> Atualize esta seção ao final de cada entrega. Um agente novo deve começar por ela.

**Última atualização:** 2026-12-15

**Onde paramos:** fundação documental concluída e enviada em PR (`docs/fundacao-documentacao` → `main`). Contém `docs/SPEC.md` (revisão 1.1), `CLAUDE.md`, `ROADMAP.md`, `docs/architecture.md`, `docs/threat-model.md`, ADRs 0001–0010, README, SECURITY, CONTRIBUTING, CODE_OF_CONDUCT, templates do GitHub e `.gitignore`. Não há código nem testes.

**Próximo passo:** depois que a PR de documentação for mergeada, atualizar `main` local e iniciar o M0 em branch própria (`feat/m0-fundacao`), seguindo o `ROADMAP.md`. Ao concluir o M0, preencher "Comandos" no `CLAUDE.md` com o que realmente funcionou, registrar comandos e saídas neste arquivo e marcar as caixas do `ROADMAP.md`.

**Estado do git:** remoto `https://github.com/Cosmess/secforge-ai`. `main` tem só o commit da licença Apache-2.0 (única exceção à regra de não commitar em `main`, necessária para criar a base). Todo o resto entra por PR.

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
- `node` e `npm` em `/opt/homebrew/bin`; `uv` não está instalado; Docker 29.x disponível.
- A proposta original (v1.0) não foi versionada; `docs/SPEC.md` (1.1) é a única fonte de requisitos e lista as mudanças em relação à 1.0.

## Milestones

| Marco | Estado | Observação |
|---|---|---|
| Fundação documental | Concluída | Documentos, ADRs e arquivos de comunidade; sem código |
| M0 — Fundação | Não iniciado | |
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

### Riscos e pendências conhecidos

- Sandbox do Chromium em container e egress proxy exigem spike antes do M1.
- Armazenamento de segredos na instalação local precisa de ADR antes do M3.
- Numeração do OWASP LLM 2026 não conferida na fonte oficial; fazer no início do M2.
