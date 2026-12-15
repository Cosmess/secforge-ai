# ADR-0008: Python no núcleo e engines por processo isolado

- **Estado:** Aceito
- **Data:** 2026-12-15

## Contexto

O núcleo usa Python (Pydantic, Typer, FastAPI, Playwright Python). O Promptfoo é do ecossistema Node; PyRIT e garak são Python, mas com dependências pesadas e capacidades ofensivas que não devem rodar no processo principal.

## Decisão

Implementar o núcleo em Python. Integrar engines externos por **adaptadores de engine** que executam um processo com executável e argumentos fixos (sem interpolação de shell), entrada validada, timeout, limite de saída e contrato versionado. Cada engine declara versão, capacidades, licença, modos local e remoto e fluxo de dados. Funcionalidades remotas ficam desligadas por padrão e exigem opt-in. Um engine indisponível nunca resulta em `PASS`. Os engines são dependências opcionais, instaladas à parte e não incluídas na imagem padrão.

## Alternativas consideradas

- Núcleo em Node: perde o ecossistema Python de avaliação de IA.
- Importar as bibliotecas diretamente: acopla o processo principal a dependências e licenças pesadas.

## Consequências

Mais código de adaptação e testes de compatibilidade por fixtures de formato e versão. Em troca, o núcleo continua pequeno, auditável e funcional sem nenhum engine.
