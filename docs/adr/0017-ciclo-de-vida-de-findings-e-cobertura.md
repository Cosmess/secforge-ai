# ADR-0017: Ciclo de vida de findings, não aplicável e cobertura

- **Estado:** Aceito
- **Data:** 2026-12-15
- **Relaciona:** ADR-0016, SPEC §8.3 e §9.2

## Contexto

A SPEC define os estados de `TestResult` e de `Finding`, mas não as transições entre estados de finding, quem declara `NOT_APPLICABLE`, nem como o relatório expõe cobertura sem sugerir certificação.

## Decisão

**Transições de finding** (`secforge.assessment.triage`), sempre decisão humana registrada com data:

| De | Para |
|---|---|
| `candidate` | `needs_review`, `confirmed`, `false_positive`, `accepted_risk` |
| `needs_review` | `confirmed`, `false_positive`, `accepted_risk` |
| `confirmed` | `resolved`, `accepted_risk` |
| `accepted_risk` | `reopened`, `resolved` |
| `resolved`, `false_positive` | `reopened` |
| `reopened` | `needs_review`, `confirmed`, `false_positive`, `accepted_risk`, `resolved` |

`candidate` só nasce de um FAIL. `confirmed` exige evidência; `accepted_risk` exige responsável e expiração futura; risco aceito vencido volta a `reopened`. Nenhuma transição volta no tempo.

**`NOT_APPLICABLE`** só por declaração do operador, com justificativa (`--not-applicable TESTE=justificativa`). O teste não é executado, não gera finding e a justificativa vai para o relatório. Nunca é inferido automaticamente: ausência de capacidade continua `NOT_TESTED`.

**Cobertura.** O relatório lista **todas** as categorias de cada edição registrada, com os testes que as referenciam e as contagens por estado. Categorias sem teste aparecem como lacuna, não são omitidas. Não há score agregado (SPEC §9.2).

## Consequências

- A persistência do histórico de transições fica para o M3 (SQLite); aqui a regra é validada e testada.
- Com o catálogo atual, a cobertura deixa visível que 7 de 10 categorias de cada edição ainda não têm teste.
