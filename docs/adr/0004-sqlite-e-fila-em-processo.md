# ADR-0004: SQLite e fila em processo

- **Estado:** Aceito
- **Data:** 2026-12-15

## Contexto

O produto é self-hosted para um operador, com poucas escritas por segundo (progresso de job, resultados, revisões) e muitas leituras. A proposta inicial previa PostgreSQL, Redis e Celery. O objetivo de instalação é um único comando.

## Decisão

Usar SQLite em modo WAL via SQLAlchemy 2 e Alembic, e uma fila em processo (`asyncio`) com jobs e checkpoints persistidos no banco. Há um único processo escritor. O banco fica em volume local do Docker, nunca em sistema de arquivos de rede. Progresso em tempo real é mantido em memória e enviado por SSE; gravações são em lote. Evidências ficam em arquivos, com metadados no banco. Backup usa a API de backup do SQLite.

## Alternativas consideradas

- **PostgreSQL + Redis + Celery:** escala e multiusuário, ao custo de três serviços adicionais e de uma instalação mais frágil.
- **Arquivos soltos:** sem consultas, migrações nem integridade referencial.

## Consequências

- Instalação simples e menos superfície de ataque.
- Multiusuário e múltiplos workers deixam de ser suportados (SPEC §15).
- Evitar recursos exclusivos do SQLite e manter uma camada de repositório, para que uma troca de banco por terceiros não exija reescrita.
- Ativar `foreign_keys` e WAL na inicialização e testar migrações no CI.
