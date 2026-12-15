# ADR-0003: Monorepo com pacote Python único

- **Estado:** Aceito
- **Data:** 2026-12-15

## Contexto

A proposta inicial previa `apps/`, `packages/`, `workers/` e `agents/`. Com execução em um processo (ADR-0004), essa divisão não corresponde a fronteiras reais de implantação.

## Decisão

Manter um repositório com um único pacote Python `secforge` em `src/`, subdividido em módulos (`domain`, `scope`, `policies`, `assessment`, `adapters`, `engines`, `evaluators`, `evidence`, `reports`, `api`, `cli`), mais `web/` para a UI, `catalog/`, `schemas/` e `labs/`. As fronteiras são impostas por teste de arquitetura: `domain` não depende de FastAPI, Playwright, SDKs de LLM, SQLAlchemy nem clientes HTTP.

## Alternativas consideradas

- Vários pacotes publicáveis: custo de versionamento e release sem benefício hoje.
- Vários repositórios: isolamento prematuro.

## Consequências

Menos cerimônia de build e de release. Se um módulo precisar de ciclo próprio de release no futuro, a fronteira já está testada e a extração é viável.
