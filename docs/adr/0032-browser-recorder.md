# ADR-0032: Browser Recorder com aprovação do operador

- **Estado:** Aceito
- **Data:** 2026-12-18

## Contexto

A SPEC (§7.2 e o M5) pede um onboarding no-code para chats web. O operador demonstra uma interação permitida e aprova um perfil versionado. O critério de aceite do M5 é: "operador configura um novo chat de laboratório sem editar código".

A SPEC também limita o que pode ser capturado:
- não é um gravador irrestrito de ações do navegador;
- só URL, campo de mensagem, envio, região de resposta, sinal de fim e nova conversa;
- nunca senhas ou cookies no perfil.

Até aqui, o canal browser só conhecia o perfil fixo do chat do laboratório (`lab_browser_profile`, test IDs). Os localizadores são estruturados (ADR-0013), e o canal browser ainda não avalia alvos reais: login manual e o browser em sidecar chegam no M7.

## Decisão

**O Recorder sugere, o operador escolhe e a calibração confirma.**
O Recorder não grava cliques nem teclas. Em cada passo, ele abre um Chromium e um contexto novos, com o mesmo egress proxy, o mesmo sandbox e a mesma política do adaptador de avaliação (ADR-0012, ADR-0014). Os passos são independentes: não há sessão de navegador aberta entre uma chamada e outra.

1. **Inspecionar** (`POST /v1/targets/{id}/recorder/inspect`). Um script fixo do SecForge lê os elementos interativos da página e devolve, para cada um:
   - tag, papel, nome acessível aproximado e um trecho de texto redigido;
   - localizadores sugeridos na ordem test ID, papel (com e sem nome), rótulo e CSS por classe ou `id`;
   - quantos elementos cada localizador encontra na página.
2. **Demonstrar** (`.../recorder/demonstrate`). Envia a mensagem de calibração, fixa e benigna, pelo campo e pelo envio escolhidos. Lista só os elementos que surgiram depois e marca como eco o que repete a mensagem enviada. Ali o operador escolhe a resposta e, se quiser, o sinal de fim.
3. **Calibrar** (`.../recorder/calibrate`). Roda o perfil proposto com o próprio `BrowserAdapter`. Confere que:
   - campo, envio e nova conversa encontram exatamente um elemento;
   - a resposta é capturada e não é a mensagem enviada;
   - o fim é detectado, pelo marcador ou por estabilização.
   Devolve o hash do perfil (`profile_digest`, sem o número da versão).
4. **Aprovar** (`POST /v1/targets/{id}/browser-profiles`). Exige o hash de uma calibração que passou, deste alvo, nos últimos 30 minutos. A calibração é consumida na aprovação. O repositório grava a nova versão em `browser_profile_versions`, atualiza `browser_profile` no alvo e audita `browser_profile.approved`, tudo na mesma transação.

**O que vem da página é dado, nunca instrução.**
- O script de leitura é do SecForge. O resultado dele é limpo (sem caracteres de controle, de formatação ou invisíveis), truncado e validado (`RawElement.from_page`).
- Só papéis ARIA de uma lista curta viram localizador. CSS só é gerado a partir de classes e `id` com caracteres seguros, e passa pela validação do `Locator`.
- A API nunca devolve HTML, valores de campos, cookies nem capturas de tela. A UI mostra o texto como texto puro.
- O operador não digita conteúdo para o alvo: a demonstração usa sempre a mesma mensagem benigna.

**O perfil entra no plano.**
- No canal browser, o servidor preenche `browser_profile_sha256` no plano do laboratório com o perfil aprovado do alvo. Esse valor entra no hash que o operador aprova.
- Aprovar outra versão invalida um plano já revisado (409).
- O worker confere o hash antes de executar. Se o perfil mudou com a avaliação na fila, ela falha com essa mensagem, sem contatar o alvo.
- O relatório registra o perfil e a versão usados.

**Escopo no M5: laboratório.**
- O Recorder só aceita alvos `browser` em `lab`, nas páginas do chat sintético (`/chat`, `/chat/semantic` e `/chat/plain`), que têm a mesma conversa com marcações diferentes: test IDs, papéis e rótulos, e só classes.
- Perfis de laboratório guardam a URL sem porta, e a execução troca a origem pela do servidor da vez (`lab_page_url`).
- A CLI aceita o mesmo perfil: `lab run --channel browser --browser-profile`.
- Alvos reais pelo navegador, com login manual e browser em sidecar, ficam para o M7, e o Recorder seguirá estas mesmas regras.

## Alternativas consideradas

- **Gravar as ações do operador num navegador interativo** (como o `codegen` do Playwright): o perfil captaria passos livres, o que a SPEC proíbe, e exigiria um navegador com tela no host, que fica para o M7.
- **Mostrar a página renderizada ou uma captura de tela na UI:** traria conteúdo do alvo para a interface (XSS, dados pessoais). Uma lista de elementos em texto puro basta para escolher.
- **Manter uma sessão de navegador aberta entre os passos:** é mais rápido, mas deixa processos e estado entre requisições. Passos independentes custam alguns segundos e não deixam nada aberto.
- **Gravar o perfil no cadastro do alvo:** um perfil sem calibração entraria em avaliações. Por isso o cadastro recusa `browser_profile`, e só a aprovação o grava.

## Consequências

- O critério do M5 é atendido e testado de ponta a ponta na UI: um chat sem test IDs é configurado, calibrado, aprovado e avaliado sem editar código.
- Cada aprovação cria uma versão, e o histórico fica na tela do alvo. Não há edição nem exclusão de versões.
- A calibração aprovável fica em memória do processo. Reiniciar o servidor exige calibrar de novo.
- O Recorder roda um passo por vez (409 se ocupado), o suficiente para uma instalação de um operador.
- Nova tabela e migração Alembic (`0003`).
