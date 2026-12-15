# ADR-0012: Egress proxy com política para o navegador

- **Estado:** Aceito
- **Data:** 2026-12-15
- **Relaciona:** ADR-0005 (modo endurecido), ADR-0010 (escopo deny-by-default)

## Contexto

O navegador renderiza conteúdo hostil, e uma página pode tentar alcançar destinos fora do escopo por imagem, fetch, iframe, redirect ou WebSocket. A proposta original contava com a interceptação de requisições do Playwright e deixava um egress proxy para o M7. Antes de decidir, medimos em um spike (Playwright 1.66, Chromium headless 160) o que cada camada bloqueia, com um servidor "de fora" contando as requisições recebidas.

| Camada testada | Fetch, imagem, WebSocket | Redirect para IP literal | Redirect para o mesmo host em outra porta |
|---|---|---|---|
| Nenhuma (controle) | vazou | vazou | vazou |
| Só interceptação do Playwright (`context.route`) | bloqueou | **vazou**: a rota não vê saltos de redirect | não testado (a rota não vê o salto) |
| Só `--host-resolver-rules` (`MAP * ~NOTFOUND`) | bloqueou, inclusive IP literal | bloqueou | **passaria**: a regra olha só o host, não a porta |
| Egress proxy com política | bloqueou | bloqueou | bloqueou |

Com o proxy, um POST legítimo com corpo passou normalmente, e o servidor de fora recebeu zero requisições em todas as tentativas.

## Decisão

Desde o M1, todo o tráfego do Chromium passa por um **egress proxy em processo** (`secforge.adapters.browser.egress.EgressProxy`):

- Chama `PolicyEngine.check_url` para cada requisição HTTP e cada túnel `CONNECT` (HTTPS e WebSocket), inclusive cada salto de redirect.
- Conecta **somente** aos IPs devolvidos pela decisão, sem resolver o nome de novo, o que fecha a janela de DNS rebinding.
- Escuta só em 127.0.0.1; o Chromium é iniciado com `bypass: <-loopback>` para que nem loopback escape do proxy.
- Registra cada tentativa (permitida ou negada) para auditoria.

Camadas complementares: `--host-resolver-rules=MAP * ~NOTFOUND , EXCLUDE 127.0.0.1` (falha fechada se algo desviar do proxy), contextos isolados por sessão, downloads e service workers bloqueados.

## Alternativas consideradas

- **Só interceptação do Playwright:** insuficiente (redirects escapam), demonstrado no spike.
- **Só regras de resolução:** não controlam porta nem esquema.
- **`route.fetch` com redirects manuais:** a requisição sai do driver Node, fora das regras do Chromium, e reabre DNS rebinding.
- **Esperar o M7:** deixaria o M1 com uma falha de escopo conhecida.

## Consequências

- O M7 passa a ser sobre mover este mesmo proxy para fora do processo (sidecar), não sobre criá-lo.
- O proxy não inspeciona TLS: dentro de um túnel aprovado, o conteúdo é ponta a ponta. A decisão é por host, porta e IP, não por caminho em HTTPS.
- HTTP simples é repassado com `Connection: close`, uma conexão por requisição; adequado ao volume de uma avaliação, não a navegação intensa.
- Testes de segurança cobrem o proxy sem navegador (cliente HTTP bruto) e com Chromium real (página hostil no laboratório).
