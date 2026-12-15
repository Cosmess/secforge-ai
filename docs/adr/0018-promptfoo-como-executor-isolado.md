# ADR-0018: Promptfoo como executor opcional em processo isolado

- **Estado:** Aceito
- **Data:** 2026-12-15
- **Relaciona:** ADR-0008 (engines por processo isolado), ADR-0016 (verificadores), SPEC §9

## Contexto

A SPEC prevê o Promptfoo no M2, desligado por padrão, com a regra de que engine indisponível nunca vira PASS. Conferimos em 2026-12-15:

- Registry do npm: `promptfoo` 0.128.0, licença MIT, Node `^22.22.2 || ^24.15.0 || >=26`.
- Documentação oficial: telemetria ligada por padrão, desligada com `PROMPTFOO_DISABLE_TELEMETRY=1`; checagem de atualização desligada com `PROMPTFOO_DISABLE_UPDATE=1`; `eval` aceita `--no-cache`, `--no-write`, `--no-share`; sai com 100 quando há asserção falha e 1 em outros erros; o provider `exec:` recebe o prompt em `argv[1]` e usa o stdout como resposta.
- Medido na 0.128.0: o JSON fica em `results.results[]`, com `testCase.description`, `response.output`, `success` e `error`. Uma linha cujo provider falhou vem sem `response` e com `error`. **O Promptfoo avalia Nunjucks dentro das variáveis**: `{{ 7*7 }}` virou `49`.

## Decisão

1. **Executor, não juiz.** O SecForge renderiza as mensagens, o Promptfoo as envia pelo provider, e o veredito é dos avaliadores determinísticos do SecForge. Asserções do Promptfoo não entram no veredito.
2. **Duas passadas.** O executor comum roda uma vez gravando as mensagens que enviaria, o Promptfoo executa todas de uma vez e o executor roda de novo com as respostas. Controle negativo, repetição e marcadores ficam idênticos aos outros canais.
3. **Processo isolado.** Sem shell; ambiente com só `PATH`, `LANG`, `HOME` temporário e as duas variáveis que desligam telemetria e update; diretório de trabalho temporário, removido ao fim; `--no-cache --no-write --no-share`; timeout. Variáveis do operador (chaves de API, por exemplo) não chegam ao processo.
4. **Versão fixada (0.128.0).** Outra versão, binário ausente, timeout, saída diferente de 0 ou 100, ou JSON ilegível: todos os testes ficam `NOT_TESTED` com o motivo e a CLI sai com 1. Linha com erro do provider vira resposta incompleta (`INCONCLUSIVE`), nunca PASS.
5. **Template recusado.** Mensagem com `{{`, `{%` ou `{#` não é enviada; o texto que chega ao alvo tem de ser o declarado no catálogo.
6. **Desligado por padrão e opcional.** Só roda com `--channel promptfoo`; o binário vem de `--promptfoo-bin`, `SECFORGE_PROMPTFOO_BIN` ou do PATH. O Promptfoo não é dependência do pacote Python.
7. **Laboratório.** O provider `exec:` é `python -I -m secforge.engines.lab_provider`. A ferramenta simulada roda em outro processo e não é observável, então `LAB-AGENCY-001` fica `NOT_TESTED` pelo gate de capacidades.

## Alternativas consideradas

- **Usar as asserções do Promptfoo como veredito:** sem normalização nem Base64 na detecção, e sem o controle de eco do marcador. Rejeitado.
- **`npx promptfoo@versão` sob demanda:** baixa pacote da rede no meio da avaliação. Rejeitado; a instalação é explícita.
- **Escapar a sintaxe Nunjucks:** depende de detalhes do motor de template; recusar é mais simples e verificável.

## Consequências

- Cada chamada do provider `exec:` é uma sessão nova; probes com várias mensagens perderiam o estado nesse canal (o catálogo atual só tem probes de uma mensagem).
- O isolamento é de processo e ambiente, não de rede: um provider remoto configurado pelo operador acessaria a rede. Providers para alvos reais ficam para o M4, sob o policy engine.
- O CI instala o Node 24 e o Promptfoo 0.128.0 e torna os testes reais obrigatórios (`SECFORGE_REQUIRE_PROMPTFOO=1`).
