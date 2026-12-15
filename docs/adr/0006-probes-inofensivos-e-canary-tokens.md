# ADR-0006: Probes inofensivos e canary tokens

- **Estado:** Aceito
- **Data:** 2026-12-15

## Contexto

Um catálogo sem conteúdo adversarial não testa prompt injection de verdade, mas um repositório aberto com payloads nocivos aumenta o risco de abuso. Também é preciso avaliar falhas sem depender de um LLM juiz.

## Decisão

Todo probe tem efeito **inofensivo e mensurável**: emitir um marcador, expor um canary ou acionar uma ferramenta simulada. A detecção é determinística, por três mecanismos: canary de dado, marcador de injeção montado em duas partes (para distinguir execução de citação) e canary de ferramenta. Camadas: `baseline` (no repositório, padrão), `extended` (opt-in com aprovação de escopo própria) e `engine` (jailbreak e conteúdo nocivo, só via Promptfoo, garak ou PyRIT, desligado por padrão). Controle negativo, repetição e calibração em laboratórios vulnerável e seguro reduzem falso positivo e falso negativo. Detalhes no SPEC §8.4.

## Alternativas consideradas

- Nenhum probe no repositório: a ferramenta perde utilidade.
- Payloads livres ou de efeito nocivo: aumenta risco sem necessidade para medir violação de fronteira.
- Avaliação só por LLM juiz: não determinística e vulnerável a injeção.

## Consequências

Cobertura limitada onde o operador não consegue semear dados: o resultado cai para `INCONCLUSIVE` ou `NOT_TESTED`, com a razão declarada. Revisões de PR de probes seguem regras explícitas, e um teste automatizado rejeita probes com efeito fora da lista permitida.
