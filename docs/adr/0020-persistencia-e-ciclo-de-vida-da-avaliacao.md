# ADR-0020: Modelo de persistência e ciclo de vida da avaliação

- **Estado:** Aceito
- **Data:** 2026-12-15
- **Relaciona:** ADR-0004 (SQLite e fila em processo), ADR-0017 (findings), ADR-0019 (segredos), SPEC §11

## Contexto

O M3 transforma a CLI em plataforma: projetos, alvos, autorizações, avaliações com estado, resultados, findings com triagem e auditoria precisam sobreviver a reinícios. Os contratos Pydantic do domínio já validam cada objeto, e o relatório canônico é o formato de troca.

## Decisão

1. **Contrato como fonte de verdade.** Cada tabela guarda o JSON canônico do contrato em `data` e repete em colunas só o que é filtrado, ordenado ou restringido (estado, alvo, datas, fingerprint). Na leitura, o repositório revalida o contrato.
2. **Uma porta de escrita.** `secforge.store.Store` é o único código que escreve no banco. Cada escrita é uma transação que inclui o evento de auditoria. API, UI e fila chamam o repositório e não montam SQL.
3. **Regras no repositório, não na API:**
   - alvo fora de `lab` só ganha avaliação com autorização do próprio alvo, no mesmo ambiente e dentro da validade. A negação é auditada (`scope.denied`) mesmo sem criar nada;
   - `queued` e `running` revalidam a autorização. Autorização revogada ou vencida antes de rodar leva a `expired`;
   - a chave de idempotência devolve a mesma avaliação se o plano for igual (hash canônico do plano) e é conflito se o plano mudar.
4. **Ciclo de vida** (`secforge.assessment.lifecycle`, puro): `draft → planned → queued → running → completed | partial | failed`, com `running → cancelling → cancelled` (cancelamento solicitado ≠ efetivado) e `planned | queued → expired | cancelled`. Estados finais não saem. Relatório gravado durante `cancelling` encerra como `cancelled`.
5. **O relatório é um retrato.** `save_report` grava o relatório canônico completo e, na mesma transação, resultados, findings e evidências em tabelas próprias. A triagem altera a tabela de findings e o histórico (`finding_transitions`), nunca o relatório gravado.
6. **Triagem com responsável e justificativa.** Cada transição de finding grava `actor`, `justification`, origem, destino e horário. A expiração de risco aceito é atribuída a `system`.
7. **SQLite:** datas em texto ISO 8601 UTC com fuso obrigatório; `CHECK` nos enums de estado e chaves estrangeiras ativas (defesa em profundidade além do repositório); WAL, `busy_timeout` de 5 s, diretório 0700 e banco 0600.
8. **Alembic embutido no pacote**, sem `.ini`; `Store.open` migra até a última revisão. Um teste compara os modelos com o banco migrado e falha se faltar migração; outro faz downgrade e upgrade completos.
9. **Extra `server`.** SQLAlchemy, Alembic e `cryptography` são opcionais. A CLI básica (`lab`, `catalog`, `report`) não os importa, e um teste garante isso.

## Alternativas consideradas

- **Só colunas, sem JSON canônico:** duplica a validação e quebra a cada campo novo do contrato.
- **Só JSON, sem colunas:** sem índices, chaves estrangeiras nem restrições.
- **Regras de escopo na API:** um segundo cliente (fila, CLI) poderia contorná-las.

## Consequências

- Mudança em modelo exige migração, e o teste de comparação garante que ela exista.
- Migrações com `render_as_batch`, porque o SQLite recria a tabela para alterá-la.
- Lease, heartbeat e retomada após crash usam colunas já criadas (`lease_owner`, `lease_expires_at`) e serão implementados com a fila (M3b).
