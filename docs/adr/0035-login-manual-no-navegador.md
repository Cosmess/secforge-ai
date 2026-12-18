# ADR-0035: Login manual no navegador, com MFA

- **Estado:** Aceito
- **Data:** 2026-12-18
- **Relaciona:** ADR-0010 (autorização de escopo), ADR-0012 (segredos), ADR-0033 (browser em sidecar), ADR-0034 (alvos reais pelo browser)

## Contexto

O ADR-0034 deixou de fora os chats que exigem login. Muitos chats corporativos usam SSO, MFA ou CAPTCHA, e o SecForge não deve guardar senhas nem burlar esses controles (CLAUDE.md, SPEC §7.1). A SPEC pede um navegador interativo em que o operador faz o login à mão e a avaliação reaproveita a sessão (§7.1, §9), com o storage state cifrado, com prazo e nunca exportado (modelo de ameaças, T-12).

## Decisão

**O operador faz o login à mão num navegador remoto do modo endurecido. O SecForge guarda só o storage state dos hosts autorizados, cifrado e com prazo, e o usa nas avaliações daquele alvo.**

1. **Onde vale.** Só em alvos reais do canal browser (staging ou produção autorizada), no modo endurecido (ADR-0033), com uma autorização de escopo vigente do próprio alvo e uma URL na origem de `base_url`. São as mesmas regras do Recorder em alvo real (ADR-0034).
2. **Sessão de login.** `POST /v1/targets/{id}/login-sessions` abre a página num contexto novo do Chromium do sidecar, atrás do egress proxy com a autorização. Há uma sessão por vez na instalação, com prazo de 5 minutos sem uso e 15 minutos no total. O identificador da sessão é aleatório e vale só enquanto ela existe.
3. **Interação.** O operador vê quadros JPEG de 1280x800 (`GET .../frame`) e envia ações (`POST .../actions`): clique em coordenadas da página, texto para o campo em foco (até 512 caracteres), teclas de uma lista fechada (Enter, Tab, Backspace, setas e poucas outras; sem combinações) e rolagem. O texto vai direto ao navegador. Ele não é guardado nem registrado em log, auditoria ou relatório. Os quadros vão só para a tela do operador; não são guardados nem chegam a relatórios ou ao LLM. A UI mostra o campo de texto oculto e descarta o valor depois de enviá-lo.
4. **Conclusão.** `POST .../finish` lê o storage state do contexto, mantém só os cookies e as origens que valem para os hosts da autorização e fecha o navegador. O resultado é cifrado com a chave de segredos (AES-GCM, AAD com o alvo), com teto de 256 KiB, e guardado na tabela `browser_sessions`, uma por alvo, com prazo de 8 horas. Sem nenhum cookie ou origem do alvo, nada é guardado. A API só devolve metadados: autorização, contagens, criação e prazo. O conteúdo nunca sai da API, nem no backup em texto plano: o banco guarda só o texto cifrado.
5. **Uso.** O Recorder e a avaliação de alvo real copiam a sessão vigente para cada contexto novo, filtrada de novo aos hosts da autorização em uso. A prévia do plano declara a sessão (`browser_session: true`), e isso entra no hash do plano. Se a sessão vencer ou for removida antes da execução, a avaliação falha com mensagem clara, em vez de rodar sem login. O relatório registra a limitação "executado com a sessão autenticada pelo operador", sem cookies nem credenciais.
6. **Auditoria.** Início do login (alvo, autorização e host), sessão guardada e sessão removida. Nunca o que foi digitado, a URL completa nem os cookies.

## Consequências

- Chats com SSO e MFA podem ser avaliados sem que o SecForge conheça senha ou segundo fator. O operador responde ao MFA como faria em qualquer navegador.
- O SecForge não automatiza login e não contorna CAPTCHA nem MFA. Se o alvo exigir isso de novo no meio da avaliação, os testes falham ou ficam inconclusivos.
- Uma sessão guardada dá acesso ao alvo como aquele usuário enquanto vale. Os controles são: cifra em repouso, prazo de 8 horas, remoção a qualquer momento (`DELETE /v1/targets/{id}/browser-session`), filtro de hosts e uso só pelo executor. Use um usuário de teste com o menor privilégio possível.
- Os quadros mostram a página como o operador a veria, inclusive dados do usuário logado. Eles existem só durante a sessão de login.

## Alternativas consideradas

- **Guardar usuário e senha e automatizar o login:** quebra com MFA e SSO, exige guardar credenciais e se aproxima de contornar controles de autenticação. Rejeitado.
- **Importar cookies colados pelo operador:** fácil de implementar, mas leva cookies de fora do escopo e de outros sites para o banco e incentiva copiar sessões de navegadores pessoais. Rejeitado.
- **Streaming de vídeo (CDP screencast ou VNC):** mais fluido, mas abre um canal de baixo nível com o navegador e exige mais superfície na API e na CSP. Quadros sob demanda bastam para um login. Rejeitado por agora.
- **Sessão sem prazo:** mais cômoda para avaliações recorrentes, mas amplia a janela de abuso de um banco vazado junto com a chave. Rejeitado.
