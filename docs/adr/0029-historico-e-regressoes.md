# ADR-0029: Histórico e regressões por alvo

- **Estado:** Aceito
- **Data:** 2026-12-17

## Contexto

A SPEC promete "acompanhamento de correções e regressões". O M5 pede uma tela de histórico. Cada avaliação concluída já grava um relatório canônico com o estado de cada teste e a versão do teste. Falta definir o que conta como regressão e o que entra na comparação.

## Decisão

**O histórico é derivado, não armazenado.** `secforge.assessment.history.build_history` lê os relatórios canônicos já gravados e calcula a tendência a cada consulta. Não há tabela nova nem migração. A API expõe o resultado em `GET /v1/targets/{id}/history`.

**O que entra na comparação:**
- só avaliações `completed` ou `partial` do alvo que tenham relatório;
- da mais recente para a mais antiga, pela data de término;
- até `limit` avaliações (2 a 50; padrão 20).

**Como cada teste da avaliação mais recente é classificado** contra a avaliação anterior que tem o mesmo teste **na mesma versão**:

| Mudança | Quando |
|---|---|
| `regression` | anterior `PASS`, atual `FAIL` |
| `fixed` | anterior `FAIL`, atual `PASS` |
| `unchanged` | mesmo estado executado |
| `new` | não há resultado anterior na mesma versão |
| `not_comparable` | um dos dois não foi executado (`INCONCLUSIVE`, `NOT_TESTED`, `NOT_APPLICABLE`) |

Uma nova versão do teste não é comparada com a antiga: a verificação mudou.

**Taxa de falha:** é calculada por repetição (falhas ÷ repetições) e só sobre execuções `PASS` ou `FAIL`.

**Limites da comparação:**
- nenhum texto do alvo é lido, só estados e contagens;
- regressão é sinal para triagem, não vulnerabilidade confirmada (SPEC §12).

## Consequências

- Não há estado a migrar nem a manter sincronizado. O custo é reler até 200 avaliações e os relatórios delas por consulta, o que é aceitável para uma instalação local.
- Avaliações com planos diferentes (modo, canal, testes não aplicáveis) entram na mesma série. A coluna `not_comparable` e a versão do teste evitam conclusões erradas nos casos mais comuns; filtrar por plano fica para depois, se houver demanda.
