# Auditoria de segurança do código (dezembro de 2026)

- **Data:** 2026-12-18
- **Commit auditado:** `2bbbbc5` (fim do M6).
- **Ferramenta:** skill [`security-audit`](https://github.com/cloudflare/security-audit-skill) da Cloudflare, commit `ff8913c`, no modo de revisão por unidade.
- **Modelo:** `claude-opus-5-5`, esforço médio, para revisores e checadores.
- **Limite:** é uma revisão por modelos, que leem o código sem executá-lo. Não substitui uma auditoria externa, que continua recomendada antes de uso em escala contra alvos de terceiros (ver [`security-review.md`](security-review.md)).

## Método

1. **Plano.** O `advise.cjs` da skill dividiu o repositório em 21 unidades, com 197 arquivos. Ele usou o [modelo de ameaças](threat-model.md) do projeto para orientar o que procurar.
2. **Revisão por unidade.** Cada unidade teve um revisor próprio que só lê arquivos, rodando como processo `claude -p` separado. Um autoteste confirmou antes que esses revisores não conseguem rodar shell, escrever, ler fora do repositório nem acessar a rede.
3. **Segunda checagem.** Outro agente releu cada achado contra o código e deu o veredito: confirmado, fraqueza que precisa de outro defeito, refutado ou incerto.
4. **Passada cruzada (rodada 1).** Dois agentes resolveram as 67 perguntas deixadas pelos revisores: pistas em outros arquivos, passos inferidos e as 19 invariantes declaradas na documentação. Os achados novos também passaram pela segunda checagem.
5. **Dependências.** Os 234 pacotes travados (`uv.lock` e `web/package-lock.json`) foram consultados no OSV. Nenhum alerta. Só nomes e versões públicas foram enviados.

**Não executados** (escolha de escopo, ficam como lacuna): rodada 2 da passada cruzada, ciclo de vida de sessões e tokens, pontos de entrada, busca de variantes, histórico de correções e parsers de dependências. Nesta rodada, a passada cruzada leu o ciclo de vida das autorizações, das sessões do navegador e dos tokens da API e não encontrou defeito.

## Resultado

Nove achados confirmados, todos de severidade **baixa**. Nenhum é crítico, alto ou médio. Houve também uma fraqueza que só seria explorável junto com outro defeito, e três itens foram refutados. Todos os confirmados foram corrigidos com teste de regressão. Cada teste falha sem a correção; isso foi conferido para os itens A1, A2, A4, A5 e A6.

| ID | Achado | Controle | Correção | Teste |
|---|---|---|---|---|
| A1 | Os adaptadores HTTP e de modelo cortavam a resposta antes de remover a credencial. Um eco que cruzasse o limite de caracteres deixava o começo do segredo na evidência. | T-05 | Remove o segredo do texto inteiro e só depois corta. | `test_secret_cut_at_the_response_limit_does_not_leak_a_prefix`, `test_key_cut_at_the_response_limit_does_not_leak_a_prefix` |
| A2 | O canal MCP lia respostas sem limite de bytes. Um servidor hostil podia esgotar a memória do processo. | T-11 | `McpExecution.max_response_bytes` (padrão 1 MiB, mínimo 16 KiB). O transporte conta os bytes e interrompe a leitura, e a operação falha com `response_too_large`. | `test_response_body_above_the_limit_stops_the_read`, `test_response_above_the_byte_limit_fails_the_operation` |
| A3 | Respostas MCP iam para a evidência sem `redact()`. | T-05 | Toda evidência MCP é redigida na montagem do veredito, depois da decisão, para que a redação não esconda um canary com cara de credencial. | `test_mcp_evidence_is_redacted_after_the_verdict` |
| A4 | O canary plantado pelo operador só era mascarado na forma literal. A detecção também reconhece maiúsculas e minúsculas, separadores, largura zero e Base64. Essas variantes ficavam na evidência marcada como redigida e podiam chegar ao juiz externo opcional. | T-05, fronteira 4 | `mask_canary` usa a mesma normalização da detecção. Se ainda restar algo detectável, a evidência inteira vira o marcador. Aplicada aos alvos reais e ao isolamento do MCP, que também passou a detectar variantes. | `test_planted_canary_leak_fails_and_is_masked_in_evidence[literal/lower/spaced/base64]`, `test_mask_canary_removes_every_form_the_detector_finds` |
| A5 | As regex de e-mail e de chave privada da redação custavam tempo quadrático em textos longos sem `@` ou com muitos `BEGIN`. Como o `re` segura o GIL, isso parava o processo inteiro, API inclusive. | T-11 | Partes do e-mail limitadas como na RFC 5321. O corpo PEM não pode conter `-----` e tem limite de tamanho. A transcrição do juiz ganha um pré-corte antes da redação. | `test_hostile_text_is_redacted_in_linear_time`, `test_encrypted_pem_key_with_dashes_in_headers_is_still_redacted` |
| A6 | O servidor de modelo do laboratório aceitava `Content-Length` negativo e lia até o fim da conexão. | T-11 | Comprimento inválido, zero ou negativo é recusado, como no servidor de chat do laboratório. | `test_lab_model_server_refuses_invalid_content_length` |
| A7 | O rascunho de resumo e a justificativa do juiz, textos de modelo, chegavam ao terminal com sequências de escape ANSI e OSC e com controles BiDi. | T-04 | `printable()` remove caracteres de controle e de formatação antes de gravar ou mostrar esses textos. | `test_draft_text_loses_terminal_escape_and_bidi_controls`, `test_rationale_loses_terminal_escape_controls` |
| A8 | O CI instalava o Promptfoo e o pip-audit sem lockfile, e os scripts de instalação do npm rodavam. | T-10 | `tools/promptfoo/` com `package-lock.json`, instalado com `npm ci --ignore-scripts`; `tools/pip-audit/requirements.txt` com hashes, instalado com `--require-hashes`. | CI (testes do Promptfoo obrigatórios com a instalação travada) |
| A9 | Na fraqueza combinável, sessões do navegador e segredos eram cifrados com o mesmo AAD. Com escrita no banco, um texto cifrado podia ser movido entre as duas tabelas. | T-05 | As sessões do navegador usam um domínio próprio no AAD (`secforge-browser-session:v1:`). | `test_browser_session_ciphertext_does_not_open_as_a_secret` |

Além disso, duas pistas da documentação procediam e foram corrigidas em [`operations.md`](operations.md):

- O `gh attestation verify` agora exige o workflow de release e a tag da versão (`--signer-workflow`, `--source-ref`). Os dois comandos foram conferidos na release `0.1.0`: o comando corrigido passa, e um workflow diferente é recusado.
- O `cosign verify-attestation` do SBOM aponta para o digest de cada arquitetura, onde a atestação fica, e não mais para o índice da tag.

## Refutados

- **Release a partir de qualquer tag `v*`.** Dentro do workflow não há controle possível, porque quem cria a tag controla o commit que roda. O controle efetivo é uma regra de proteção de tags nas configurações do GitHub. Hoje o repositório não tem essa regra e só o mantenedor tem acesso de escrita. Recomendação: criar uma regra que restrinja a criação de tags `v*`.
- **URLs bloqueadas no log de egress.** A lista só é contada; não vai para relatório nem para evidência.
- **Redação de até 1 MiB no juiz.** É a mesma causa raiz do A5, já corrigida.

## Consequências

- Uma sessão autenticada do navegador gravada antes da correção A9 não abre mais. Ela dura no máximo 8 horas: basta refazer o login manual. Até lá, a avaliação falha em vez de rodar sem login.
- Para rodar o Promptfoo localmente da mesma forma que o CI: `npm ci --ignore-scripts --prefix tools/promptfoo` e `SECFORGE_PROMPTFOO_BIN=tools/promptfoo/node_modules/.bin/promptfoo`.
