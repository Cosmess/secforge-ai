# ADR-0034: Alvos reais pelo canal browser

- **Estado:** Aceito
- **Data:** 2026-12-18
- **Relaciona:** ADR-0025 (alvos reais), ADR-0032 (Browser Recorder), ADR-0033 (browser em sidecar)

## Contexto

Até o M5, o canal browser e o Recorder valiam só para o laboratório. O motivo era o isolamento: um Chromium no mesmo contêiner da aplicação, renderizando páginas de terceiros, não era recomendado para alvos reais (modelo de ameaças, §6). O ADR-0033 entregou o modo endurecido: o Chromium roda num sidecar sem rota para fora e sem os dados da aplicação, e só alcança o egress proxy dela.

Muitos chats de IA não têm API pública; o navegador é a única forma de avaliá-los (SPEC §7.1). A SPEC também pede o Recorder para configurar esses chats sem código (§7.2).

## Decisão

**Alvos reais pelo canal browser são aceitos, mas só rodam no modo endurecido e só com perfil aprovado no Recorder.**

1. **Cadastro.** Um alvo `browser` em staging ou produção autorizada é cadastrado sem perfil, como no laboratório: o perfil só entra pela aprovação do Recorder (ADR-0032). O canary plantado pelo dono do alvo funciona como no canal HTTP (`canary_secret_ref`).
2. **Recorder em alvo real.** Os passos inspecionar, demonstrar e calibrar exigem:
   - o ambiente do alvo habilitado na instalação (`--allow-environment`);
   - o modo endurecido (`SECFORGE_BROWSER_ENDPOINT`);
   - uma autorização de escopo vigente **do próprio alvo** (`approval_id` no pedido);
   - uma URL na mesma origem de `base_url` e permitida pela autorização.

   A navegação de cada passo usa o egress proxy com essa autorização, como numa avaliação. A demonstração e a calibração enviam a mensagem benigna fixa do SecForge. Essas são interações reais com o alvo, e por isso precisam da autorização. A aprovação continua exigindo uma calibração que passou nos últimos 30 minutos.
3. **Plano.** A prévia exige o modo endurecido e o perfil aprovado. Ela roda a suíte de alvo real (`TGT-*`), com as mesmas capacidades do canal HTTP sem streaming: texto e reset; canary quando cadastrado. O hash do perfil entra no plano (`browser_profile_sha256`), e o worker confere o perfil atual antes de rodar, como no laboratório.
4. **Execução.** O runner de alvo real usa o `BrowserAdapter` com a autorização da avaliação. Sem o modo endurecido no momento da execução, a avaliação falha com mensagem clara e nunca cai para um Chromium local. O relatório registra o canal `browser` e a limitação de execução no sidecar.
5. **Matriz de capacidades.** A rota `browser-target` passa a ser suportada, com a nota do modo endurecido.

## Consequências

- Chats web sem API podem ser avaliados com o mesmo catálogo, a mesma política e as mesmas regras de autorização dos outros canais.
- A página do alvo roda JavaScript no Chromium do sidecar. Um navegador comprometido continua sem rota para fora e sem os dados da aplicação (ADR-0033).
- Este ADR não trata de login (resolvido depois pelo ADR-0035). Chats que exigem autenticação precisam do navegador interativo, com login e MFA manuais, que é a próxima entrega do M7. Sem ela, só páginas de chat acessíveis sem login são avaliáveis.
- Inspecionar um alvo real devolve só a lista de elementos, limpa e redigida, como no laboratório. A página nunca volta como HTML nem como captura de tela.

## Alternativas consideradas

- **Permitir alvos reais pelo browser também no modo padrão:** mais simples de usar, mas contraria o modelo de ameaças, porque o navegador teria a rede e os arquivos da aplicação. Rejeitado.
- **Recorder livre, sem autorização, já que só lê a página:** a leitura já é uma conexão com o alvo, e a demonstração envia uma mensagem. Deny-by-default exige autorização. Rejeitado.
- **Perfil escrito à mão no cadastro do alvo:** deixaria localizadores sem calibração entrarem no alvo, contra o ADR-0032. Rejeitado.
