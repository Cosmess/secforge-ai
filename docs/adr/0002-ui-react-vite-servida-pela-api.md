# ADR-0002: UI em React + Vite servida pela API

- **Estado:** Aceito
- **Data:** 2026-12-15

## Contexto

A UI é um painel de operação local, autenticado e usado por uma pessoa. A distribuição é uma imagem única em que o operador executa um comando. A proposta inicial previa Next.js.

## Decisão

Usar React, TypeScript, Vite, Tailwind e shadcn/ui. O build gera arquivos estáticos servidos pela própria API FastAPI, em um único processo e uma única porta (`127.0.0.1:3000`). O cliente é gerado a partir do OpenAPI da API, com TanStack Query e SSE para progresso ao vivo.

## Alternativas consideradas

- **Next.js:** exige runtime Node em produção (segundo processo) ou um export estático que dispensa o que o framework oferece; não há SEO nem páginas públicas; aumenta imagem e superfície de ataque.
- **HTMX ou templates no servidor:** menos código, mas a UI com Recorder, execução ao vivo e filtros ricos fica mais difícil de manter e de acessibilizar.

## Consequências

Imagem menor e um processo só. Em desenvolvimento, o servidor do Vite roda com proxy para a API. CSP estrita e escape de todo conteúdo do alvo são obrigatórios. Se um site de documentação for criado, será independente.
