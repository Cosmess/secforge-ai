# ADR-0033: Modo endurecido com o browser em sidecar

- **Estado:** Aceito
- **Data:** 2026-12-18
- **Relaciona:** ADR-0005 (imagem única e modo endurecido), ADR-0012 (egress proxy), ADR-0014 (Chromium em container), ADR-0023 (imagem da plataforma)

## Contexto

No modo padrão, o Chromium roda no mesmo contêiner da aplicação. Todo o tráfego dele vai para o `EgressProxy` em 127.0.0.1, e `--host-resolver-rules` faz qualquer nome falhar na resolução local (ADR-0012). O sandbox do Chromium fica ligado, com o perfil seccomp do ADR-0014.

Essas camadas dependem do próprio navegador obedecer às opções de lançamento. Um processo do Chromium comprometido, fora do sandbox, ainda teria:
- a rede do contêiner, com rota para a internet;
- os mesmos arquivos da aplicação: banco, chave de segredos e evidências.

A SPEC (§12 e M7) e o ADR-0005 preveem um modo endurecido para alvos reais: o browser em sidecar, com o egress proxy fora do processo do browser.

## Decisão

**O Chromium roda em outro contêiner, numa rede interna, e só alcança o egress proxy da aplicação.**

1. **Rede.** O `compose.hardened.yaml` tem duas redes:
   - `egress`, comum, só da aplicação;
   - `browser`, com `internal: true`: sem rota para fora e com a aplicação como único vizinho.

   O sidecar não publica porta e não está na rede `egress`. Mesmo que ignore o proxy, o navegador não tem caminho para a internet nem para a rede do host.
2. **Quem fixa as opções do Chromium é o sidecar.** O comando `secforge-ai browser-server` sobe o servidor do Playwright (`launchServer`, com o Node e o pacote que já vêm no Playwright para Python, na mesma versão do cliente). As opções são fixadas do lado do sidecar:
   - headless e sandbox ligado;
   - os mesmos `CHROMIUM_ARGS` do modo padrão, incluindo `--host-resolver-rules`;
   - um proxy padrão em `127.0.0.1:9`, que não responde.

   A aplicação só conecta (`chromium.connect`) e abre contextos. Ela não escolhe argumentos, executável nem sandbox. O `--no-browser-sandbox` da aplicação é ignorado nesse modo.
3. **Proxy por contexto, com credencial por sessão.** Cada contexto criado pela aplicação aponta para o `EgressProxy` dela, no endereço que ela tem na rede `browser`. Esse endereço é descoberto pela rota até o sidecar, sem enviar pacotes. Cada sessão tem usuário e senha aleatórios (`Proxy-Authorization: Basic`, comparação em tempo constante). Um pedido sem a credencial recebe 407 e nem chega ao policy engine. Um contexto sem o proxy da sessão cai no proxy padrão do sidecar, que não leva a lugar nenhum.
4. **A política não muda.** O `EgressProxy` é o mesmo do ADR-0012: decide cada conexão, saltos e WebSockets incluídos, e conecta só aos IPs aprovados. A diferença é que o proxy agora está fora do processo e do contêiner do navegador.
5. **Falha fechada.** Com `SECFORGE_BROWSER_ENDPOINT` definido e o sidecar fora do ar, a execução falha com uma mensagem clara (`BrowserSidecarError`). Ela não cai para o Chromium local. Um endpoint inválido impede o `serve` e o `lab run` de começar (saída 2).
6. **Uma imagem, dois papéis.** O sidecar usa a mesma imagem da aplicação, com outro comando. A SPEC previa uma imagem própria (`secforge-ai-browser`). A imagem única evita um segundo pipeline de release, de SBOM e de assinatura, e garante a mesma versão do Playwright nos dois lados. O contêiner da aplicação fica com o seccomp padrão do Docker, porque não roda Chromium.
7. **Registro.** O relatório anota que o Chromium rodou no sidecar. `GET /v1/settings` e a tela Configurações mostram onde roda o Chromium. O `scripts/smoke_hardened.sh`, rodado no CI nas duas arquiteturas, confere:
   - a rede interna e a ausência de rota padrão no sidecar;
   - o Chromium com sandbox no sidecar e nenhum Chromium na aplicação;
   - a avaliação do laboratório pela CLI e pela API;
   - a falha fechada com o sidecar parado.

## Consequências

- Um navegador comprometido fica sem rota para fora e sem os dados da aplicação, porque o sidecar não monta o volume.
- **Requisito (revisão do M7d):** o isolamento supõe a rede `internal: true` do Compose e o DNS embutido do Docker, que não encaminha consultas externas a partir de redes internas. Fora disso (rede do host, Kubernetes sem NetworkPolicy), o sidecar perde essa camada. O WebRTC por UDP fica desligado pela política de IP do Chromium (`disable_non_proxied_udp`), então essa saída também fica fechada; ver [`security-review.md`](../security-review.md).
- O laboratório continua funcionando no modo endurecido: o proxy da aplicação alcança o chat do laboratório em 127.0.0.1 do contêiner dela.
- A aplicação ainda é alcançável pelo sidecar na rede interna:
  - a API, em :3000, exige o token;
  - os proxies de sessão exigem a credencial da sessão.

  É um risco residual registrado no modelo de ameaças.
- O servidor do Playwright aceita qualquer cliente que alcance a porta do sidecar. Na rede interna, o único cliente possível é a aplicação.
- Contexto por proxy vale para o Chromium. Outros navegadores ficam fora de escopo.
- Avaliar alvos reais pelo canal browser, e o login manual, são entregas seguintes do M7 e vão exigir este modo.

## Alternativas consideradas

- **`playwright run-server --unsafe`:** deixaria o cliente escolher argumentos, executável e sandbox. Sem `--unsafe`, o servidor descarta `chromiumSandbox`, e o Chromium sobe sem sandbox. Rejeitado nos dois casos.
- **CDP com `--remote-debugging-port` exposto:** dá controle total do navegador a quem alcança a porta, inclusive para abrir contextos sem proxy e mudar configurações do navegador inteiro. O protocolo do Playwright expõe só o que o cliente dele usa. Rejeitado.
- **Proxy fixo no lançamento, apontando para a aplicação:** exigiria um proxy de longa duração e compartilhado entre execuções, com a aprovação de escopo trocada a cada uma. O proxy por contexto mantém uma aprovação por sessão, como no modo padrão.
- **gVisor, Kata ou VM:** isolamento mais forte, mas fora do alcance de "um `docker compose up` em qualquer máquina". Continua como opção documentada.
