# ADR-0009: Licença Apache-2.0

- **Estado:** Aceito
- **Data:** 2026-12-15

## Contexto

O projeto é open source, sem modelo comercial. É preciso uma licença permissiva, com concessão explícita de patentes, adequada a uma ferramenta de segurança usada em empresas.

## Decisão

Adotar Apache-2.0 para o código do repositório. Componentes de terceiros mantêm suas licenças; antes de redistribuir qualquer componente (por exemplo Chromium e engines), conferir a licença e registrar em documentação de terceiros.

## Alternativas consideradas

- MIT: mais simples, sem cláusula de patentes.
- AGPL-3.0: protege contra uso em rede sem retorno, mas desestimula adoção corporativa e não é necessário sem versão SaaS.

## Consequências

Uso, modificação e redistribuição livres, inclusive comerciais. O texto da licença está em `LICENSE`.
