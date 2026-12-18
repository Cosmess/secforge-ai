# Revisão de segurança: isolamento e egress (M7d)

- **Data:** 2026-12-18
- **Escopo:** controles que impedem o SecForge de alcançar algo fora da autorização de escopo e que isolam o navegador. São eles: policy engine (`secforge.scope.policy`), egress proxy do navegador (`adapters/browser/egress.py`), lançamento do Chromium e modo endurecido (`adapters/browser/adapter.py`, `sidecar.py`, `compose.hardened.yaml`), transportes com política dos canais HTTP, modelo e MCP, login manual e sessões guardadas (ADR-0035) e a autenticação da API vista da rede interna.
- **Método:** leitura independente do código, feita por um revisor que não escreveu as mudanças, com provas de conceito só em loopback: o `PolicyEngine`, o `EgressProxy` e o Chromium reais, sem tocar alvos de terceiros. Cada achado confirmado virou um teste de regressão que falha sem a correção. Isso foi conferido para F1 e F7.
- **Limite:** é uma revisão interna do projeto, não uma auditoria externa. Ela não cobre o kernel, o Docker, o Chromium nem dependências além do uso que o SecForge faz deles.

## Achados

| ID | Controle | Achado | Severidade | Situação |
|---|---|---|---|---|
| F1 | Todo tráfego do navegador passa pelo egress proxy (ADR-0012, T-02) | WebRTC por UDP não usa proxy HTTP. Uma página com `RTCPeerConnection` e um servidor `stun:`/`turn:` mandava pacotes UDP direto para qualquer IP, sem decisão da política e sem registro. No modo padrão, isso alcançava a rede do contêiner; no modo endurecido, só a rede interna o continha. | Média (alta fora de uma rede isolada) | Corrigido: `--force-webrtc-ip-handling-policy=disable_non_proxied_udp` fixado nos argumentos do Chromium, local e no sidecar. Teste `tests/browser/test_browser_webrtc.py` (um socket UDP local não recebe nada). |
| F2 | Um pedido decidido e registrado por conexão (ADR-0012) | No caminho HTTP sem túnel, depois do primeiro pedido o proxy repassava os bytes seguintes do cliente sem analisar. Um destino aprovado que ignorasse `Connection: close` permitia pedidos seguintes sem política e sem registro, com a credencial do proxy, e a revogação não valia para eles. | Média | Corrigido: só o corpo declarado (`Content-Length`) segue; corpo chunked recebe 411; a resposta volta com `Connection: close`; a conexão fecha. Teste com destino keep-alive em `tests/security/test_egress_proxy.py`. |
| F3 | Porta autorizada | `GET https://…` em forma absoluta, sem CONNECT, era aprovado para a 443, mas o proxy conectava na 80 e em claro. O Chromium sempre usa CONNECT para https, então só outro cliente com a credencial chegaria aqui. | Baixa | Corrigido: pedido sem túnel que não seja `http` recebe 400. Teste em `test_egress_proxy.py`. |
| F4 | Bloqueio de metadata e endereços especiais | Passavam pela política, mesmo com redes privadas autorizadas: metadata IPv6 do GCP (`fd20:ce::254`), metadata da OCI (`192.0.0.192`) e a faixa IPv6 de serviços da AWS (`fd00:ec2::/32`, além do `::254`). Passavam também sem essa autorização: o WireServer do Azure (`168.63.129.16`, IP público) e site-local IPv6 (`fec0::/10`, que o Python marca como global). | Baixa | Corrigido: as faixas entraram na lista de metadata, e site-local é negado. Casos novos em `tests/security/test_scope_policy.py`. |
| F5 | Revogação vale na hora | A sessão de login guardava a autorização do início: revogada no meio, o navegador seguia alcançando o alvo até o prazo (15 min), e "concluir" gravava a sessão. | Baixa | Corrigido: o proxy do login relê a autorização no banco a cada conexão nova; ver, agir e concluir conferem a autorização antes e encerram a sessão se ela não vale mais. Testes em `test_browser_login.py` e `test_egress_proxy.py`. |
| F6 | O IP conectado é o IP resolvido | Um AAAA 6to4 (`2002::/16`) era normalizado para o IPv4 embutido. A checagem valia para o IPv4, mas a conexão ia para um endereço diferente do resolvido. | Info | Corrigido: 6to4 é negado. Caso novo em `test_scope_policy.py`. |
| F7 | Transporte do MCP | O transporte trocava `request.url` pelo IP e não devolvia o nome. Um redirect com `Location` relativo virava um IP e era negado como fora de escopo. É uma falha funcional, não um desvio de escopo. | Baixa | Corrigido: a URL original volta depois da conexão. Teste `tests/security/test_mcp_transport.py`. |
| F8 | Robustez do proxy | A decisão da política resolvia nomes de forma bloqueante dentro do laço de eventos, então um nome lento travava as outras conexões. O registro de egress em memória crescia sem limite, com URLs inteiras vindas do alvo. | Info | Corrigido: a decisão roda fora do laço (`asyncio.to_thread`); o registro guarda até 2.000 eventos com URLs de até 512 caracteres e conta o resto. Teste em `test_mcp_transport.py`. |

## Riscos que ficam (aceitos e documentados)

- **Túneis abertos sobrevivem à revogação.** Um túnel CONNECT já aberto segue até fechar. A revogação vale para conexões novas e, nas avaliações, no próximo ponto de controle entre testes.
- **O isolamento do sidecar depende da rede Docker.** O modo endurecido supõe a rede `internal: true` do Compose e o DNS embutido do Docker, que não encaminha consultas externas a partir de redes internas. Rodar o `browser-server` noutra rede (host, Kubernetes sem NetworkPolicy) tira essa camada. A política de WebRTC (F1) e o proxy de descarte continuam valendo.
- **O id da sessão de login aparece no log de acesso.** O id vai no caminho da URL (`/v1/login-sessions/{id}`) e entra no log de acesso do servidor. Usá-lo ainda exige o token da API, e a sessão vence em minutos.
- **NAT64 (`64:ff9b::/96`) é negado.** O Python o marca como reservado. Isso é seguro, mas impede alvos alcançáveis só por NAT64.

## Controles revisados sem achados

- **Política de URL:**
  - credenciais na URL, inclusive `\@` e `%2f@`, são negadas;
  - pontos finais e maiúsculas são normalizados;
  - pontos Unicode, hosts codificados com `%` e portas inválidas são negados;
  - nomes não ASCII ficam fora da allowlist;
  - IPv4 mapeado ou compatível, Teredo, CGNAT, 198.18/15, 0.0.0.0, broadcast, link-local e a metadata da Alibaba são negados;
  - se um único IP resolvido for proibido, a URL inteira é negada.
- **Janela da autorização:** início, fim e revogação.
- **DNS rebinding:** o proxy e os transportes HTTP, de modelo e MCP conectam só aos IPs da decisão, sem resolver de novo.
- **CONNECT:**
  - o host e a porta checados são os mesmos que o proxy conecta;
  - WebSocket passa por CONNECT;
  - o cabeçalho tem limite de 64 KiB.
- **Credencial do proxy:** comparada em tempo constante, segredo aleatório por sessão, 407 sem ela.
- **Chromium:**
  - `bypass <-loopback>`;
  - resolução local bloqueada;
  - service workers e downloads desligados;
  - erros de certificado não são ignorados;
  - no sidecar, um contexto sem proxy cai no proxy de descarte.
- **Compose e imagem:**
  - sidecar só na rede interna e sem o volume de dados;
  - `cap_drop ALL`, `no-new-privileges`, raiz somente leitura e usuário não root;
  - seccomp no sidecar;
  - API publicada só em 127.0.0.1.
- **Cliente HTTP com política:**
  - cada salto de redirect é checado;
  - a credencial é removida quando a origem muda;
  - cabeçalhos de enquadramento, cookie e autenticação são proibidos no perfil;
  - uma conexão por pedido, sem proxy do ambiente.
- **Login manual:**
  - id aleatório comparado em tempo constante;
  - uma sessão por vez, com prazos;
  - teclas de uma lista fechada;
  - estado filtrado aos hosts da autorização, de novo a cada uso;
  - cifra com AAD do alvo;
  - nada digitado em log, auditoria ou relatório.
- **API:**
  - token obrigatório em todo `/v1` menos a saúde, comparado por hash em tempo constante;
  - token na query string é recusado.

## Recomendação

Com as correções acima, os controles de isolamento e egress atendem ao que o modelo de ameaças promete (T-02, T-03 e T-12) no **modo endurecido**, que continua obrigatório para alvos reais pelo navegador. Antes de usar o SecForge contra alvos reais de terceiros em escala, uma auditoria externa independente continua recomendada.

A auditoria do código inteiro com a skill `security-audit` da Cloudflare, feita depois desta revisão, está em [`security-audit-2026-12.md`](security-audit-2026-12.md).
