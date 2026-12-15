# ADR-0015: Referências OWASP por edição, conferidas na fonte

- **Estado:** Aceito
- **Data:** 2026-12-15
- **Relaciona:** ADR-0007 (catálogo declarativo)

## Contexto

A SPEC adota o OWASP Top 10 for LLM Applications 2026 como referência principal, mantendo compatibilidade com 2025, mas a tabela de 2026 da SPEC não tinha sido conferida. A numeração mudou entre as edições (Excessive Agency é LLM06 em 2025 e LLM03 em 2026; System Prompt Leakage, LLM07 em 2025, não existe em 2026, que traz Hidden Context Exposure como LLM08), então um ID sem edição é ambíguo.

Conferimos em genai.owasp.org em 2026-12-15:

- `/llm-top-10/` lista a edição 2025 (LLM01:2025 a LLM10:2025).
- `/top-10-for-llm-applications-2026/` lista a edição 2026 (LLM01:2026 a LLM10:2026), com os mesmos nomes e a mesma ordem da tabela da SPEC §8. A página não declara status final nem data, e o download do guia ainda aponta para o documento de 2025.

## Decisão

1. O catálogo inclui um registro de frameworks (`catalog/data/frameworks/owasp-llm.yaml`, schema `framework.v1.json`) com as duas edições: ID, nome e URL oficial de cada categoria, a fonte e a data de conferência. Só referências; o texto das categorias fica na fonte oficial.
2. O carregador rejeita qualquer `FrameworkRef` que não exista na edição citada.
3. Todo testcase do catálogo embutido referencia **as duas edições**, com 2025 primeiro (edição estável). O finding usa a primeira referência como categoria e lista as demais em `related_categories`.
4. A equivalência entre edições é declarada caso a caso pelo autor do testcase, não calculada: o próprio OWASP trata escopo e definições como mutáveis.

## Alternativas consideradas

- **Só 2026:** a edição ainda não declara status final e o material para download continua o de 2025.
- **Só 2025:** ignora a referência principal da SPEC e envelhece rápido.
- **Tabela de equivalência automática:** pareceria mais precisa do que é; mapeamentos 1:1 não existem para todas as categorias.

## Consequências

- Relatórios mostram as duas classificações; o resumo continua identificando 2025 como edição do catálogo.
- Quando o OWASP publicar o status final de 2026, basta atualizar o registro (data e nota) e, se for o caso, inverter a ordem das referências num ADR novo.
- Um teste garante a numeração conferida (por exemplo, LLM06:2025 e LLM03:2026 = Excessive Agency).
