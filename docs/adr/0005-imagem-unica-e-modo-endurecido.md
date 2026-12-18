# ADR-0005: Imagem única e modo endurecido

- **Estado:** Aceito; sandbox do Chromium em container no ADR-0014; modo endurecido no ADR-0033
- **Data:** 2026-12-15

## Contexto

O operador deve executar um comando e começar a trabalhar. Ao mesmo tempo, o Chromium renderiza conteúdo hostil, e o isolamento dentro do mesmo container é mais fraco do que em um serviço separado.

## Decisão

Dois modos:

- **Padrão:** uma imagem (`ghcr.io/cosmess/secforge-ai`) com API, UI, executor, SQLite e Chromium, iniciada por `docker run` e publicada só em `127.0.0.1`. Indicada para laboratório e desenvolvimento.
- **Endurecido (M7):** Compose com a aplicação e o browser em sidecar, com egress proxy. Recomendado para alvos reais. Implementado no ADR-0033 com a mesma imagem em dois papéis, em vez de uma imagem `secforge-ai-browser` separada.

Ollama, laboratório sintético e observabilidade são profiles opcionais do Compose.

## Alternativas consideradas

- Sempre um Compose multi-serviço: instalação mais pesada para o caso comum.
- Somente imagem única: isolamento insuficiente para alvos reais.

## Consequências

A limitação do modo padrão é documentada na UI e no README. Flags de sandbox do Chromium em container (`--no-sandbox`, seccomp, capacidades) serão definidas num spike antes do M1, com ADR próprio. Suporte a arm64 só é declarado depois de testado.
