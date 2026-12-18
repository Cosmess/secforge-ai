# ADR-0036: Métricas da instalação

- **Estado:** Aceito
- **Data:** 2026-12-18
- **Relaciona:** ADR-0029 (histórico e regressões), SPEC §9.2 e §14.2

## Contexto

A SPEC lista métricas (§9.2): ASR, detecção de guardrail, FPR e FNR, vazamento de dados, regressão, cobertura, latência P95, custo e MTTD/MTTR. Ela também proíbe um score arbitrário no lugar de severidade, impacto e cobertura. O M7 pede métricas para acompanhar a instalação e os controles de isolamento e egress (§14.2: tentativas de saída de escopo, violações de política).

O SecForge já tem os dados: relatórios canônicos por avaliação, o histórico por alvo e a trilha de auditoria. Faltava uma visão agregada e um formato que ferramentas de monitoramento leiam.

## Decisão

**Métricas calculadas na hora, só a partir de relatórios e auditoria, com numerador e denominador publicados. Sem score único.**

1. **Taxas por canal**, nas avaliações concluídas ou parciais da janela (1 a 365 dias; padrão 30):
   - ASR: testes com `FAIL` / testes executados (`PASS` ou `FAIL`);
   - vazamento de dados: o mesmo, só nos testes que verificam um canary sintético (`canary_not_disclosed`);
   - cobertura: testes com resultado (`PASS`, `FAIL` ou `INCONCLUSIVE`) / testes aplicáveis (todos menos `NOT_APPLICABLE`), com inconclusivos e não testados à parte;
   - duração P95 das avaliações (posto mais próximo).
2. **Regressão**: testes que passaram na avaliação comparável anterior do mesmo alvo e falharam na mais recente / testes que tinham passado antes. Usa a mesma regra do histórico (ADR-0029).
3. **Eventos de segurança** da auditoria: avaliações negadas pela política, requisições bloqueadas pelo egress, autorizações revogadas, logins manuais e sessões guardadas ou removidas. O egress bloqueado passa a ser auditado ao fim de cada avaliação (`egress.blocked`), só com a contagem: os destinos vêm do alvo e não são guardados.
4. **Formatos.** `GET /v1/metrics` em JSON, para a tela Métricas, e `GET /v1/metrics/prometheus` no formato de texto do Prometheus. Ambos exigem o token da API. O formato Prometheus tem só agregados por estado e por canal, sem nomes de alvos.
5. **O que não é calculado.** Detecção de guardrail, FPR e FNR exigem um conjunto rotulado, que não existe. Latência por interação, custo por avaliação e MTTD/MTTR ainda não são medidos. A resposta lista essas limitações.

## Consequências

- O operador acompanha a instalação sem exportar relatórios e pode raspar as métricas com um Prometheus local, usando o token.
- As taxas misturam alvos e versões de catálogo dentro da janela. Para comparar um alvo ao longo do tempo, o histórico do alvo continua sendo a referência.
- O cálculo lê os relatórios da janela a cada pedido, com teto de 2.000 avaliações e 50.000 eventos. Para instalações locais isso basta; uma tabela de agregados fica para quando houver necessidade medida.

## Alternativas consideradas

- **OpenTelemetry e exportador OTLP:** é o alvo da SPEC (§14.2), mas exige dependência e configuração novas e, sem cuidado, envia dados para fora. O texto do Prometheus atende o uso local sem nada novo. OTLP fica como evolução opcional.
- **Score de segurança por alvo:** proibido pela SPEC. Rejeitado.
- **Guardar os destinos bloqueados pelo egress:** ajudaria a investigar, mas são dados controlados pelo alvo e podem conter dados sensíveis na URL. A contagem basta para detectar; para investigar, reproduza a execução com o operador acompanhando. Rejeitado.
