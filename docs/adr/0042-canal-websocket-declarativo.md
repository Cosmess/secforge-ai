# ADR-0042: Canal WebSocket declarativo

- **Estado:** Aceito
- **Data:** 2026-12-19

## Contexto

O canal `http` (ADR-0024) fala com APIs de chat por POST, com resposta em JSON ou SSE. Muitos chats de produto, porém, conversam por WebSocket: o navegador abre uma conexão e troca quadros JSON próprios, como login, mensagem, trechos da resposta, eventos de ferramenta e fim. Para esses alvos, o SecForge só tinha o canal browser, que exige o modo endurecido, o Recorder e um navegador inteiro para algo que é só uma troca de quadros.

O formato dos quadros varia de produto para produto, mas a forma é quase sempre a mesma:
- conectar (às vezes com credencial no handshake);
- opcionalmente, autenticar num primeiro quadro;
- enviar a mensagem num quadro;
- ler quadros até o de fim, juntando trechos no caminho.

Valem as regras de sempre:
- deny-by-default pela política, nunca pelo modelo;
- perfis declarativos, sem código vindo de YAML ou JSON;
- segredos só por referência;
- conteúdo do alvo é dado, não instrução.

## Decisão

- **Variante de transporte do canal `http`**, não um canal novo. O alvo continua sendo uma API de chat (`channel: http`, suíte `TGT-*`, mesmas condições de canary). O perfil vai no mesmo campo `http_profile`, discriminado por `transport`:
  - `HttpProfile` ganha `transport: http`, que é o padrão; perfis antigos, sem o campo, continuam valendo;
  - `WebSocketProfile` (`schemas/websocket-profile.v1.json`) usa `transport: websocket`.
  Assim, o cadastro, a prévia do plano, a matriz de capacidades e a execução reaproveitam o caminho do canal `http`.
- **Perfil declarativo:**
  - `url` `ws://` ou `wss://`, `headers` do handshake (ex.: `Origin`) e `subprotocols`;
  - `init`: até três quadros enviados ao abrir a conexão, cada um com um `wait_for` opcional;
  - `send.frame`: modelo JSON com exatamente um `{{message}}`;
  - `receive`:
    - `done`: quadro de fim, reconhecido por igualdade exata de um valor num caminho (`type == "resposta"`);
    - `text_path`: onde está o texto no quadro de fim;
    - `delta`: quadros de trecho, concatenados;
    - `error`: quadro de erro do alvo;
  - `execution`: tempo por turno, tempo de conexão, bytes por mensagem, quadros por turno, turnos por sessão e caracteres observados.
  Como no ADR-0024, só valores de string **iguais** a um marcador são substituídos, e não há curingas nem expressões. Quadros que não casam com o perfil, como ferramenta, auditoria, texto não-JSON ou binário, são ignorados até o limite de quadros por turno.
- **Credencial por referência**, de dois jeitos:
  - no handshake (`bearer` ou `header`);
  - num quadro inicial (`auth.type: frame`, marcador `{{secret}}`), que é como muitos chats autenticam depois de abrir a conexão.
  O valor é resolvido uma vez, fica só em memória e é removido de todo texto observado antes do corte, como no `HttpAdapter`.
- **Política e conexão:**
  - para a política, `ws` equivale a `http` e `wss` a `https`. O handshake é uma requisição HTTP, e aprovar o host para `https` aprova também `wss`. O esquema da autorização continua sendo `http`/`https`, e a origem do perfil é comparada com `base_url` nessa equivalência;
  - a conexão segue o desenho do `PolicyHttpClient`:
    - decisão antes de qualquer byte;
    - TCP só para os IPs aprovados na decisão, com o nome original no `Host`, no SNI e na verificação do certificado;
    - registro no egress log;
  - o handshake não segue redirect: resposta diferente de 101 vira `handshake_<status>`.
- **Biblioteca `wsproto`** (MIT, sans-IO, depende só do `h11`, que já é dependência do núcleo), com a E/S nossa em `asyncio`. Uma biblioteca de cliente pronta abriria a própria conexão e tiraria do SecForge o controle de para qual IP conectar. O `wsproto` entra no núcleo e não num extra, porque o canal `http` é do núcleo.
- **Sessão é conexão.** A conexão nasce no primeiro turno, e reiniciar a sessão abre outra. Um turno que não termina bem encerra a conexão, e os turnos seguintes da sessão voltam `session_broken`. Os casos são tempo esgotado, conexão fechada, erro do alvo, mensagem grande demais e limite de quadros. Assim, quadros atrasados nunca contaminam o turno seguinte.
- **Sem extensões.** A compressão `permessage-deflate` não é oferecida, para que o limite de bytes por mensagem valha sobre o que de fato chega.
- **Laboratório:**
  - `lab run --channel websocket` sobe um chat WebSocket sintético em 127.0.0.1 (`LabWebSocketServer`), com quadros de ruído, ping, trechos e fim;
  - o mesmo servidor tem um modo com token no quadro de login, usado nos testes;
  - a rota `http-lab` da matriz passa a listar o canal `websocket`, e a `http-target` cobre REST, SSE e WebSocket;
  - `STREAMING` fica condicionado a `receive.delta`.

## Consequências

- Chats por WebSocket passam a ser avaliados sem navegador e sem modo endurecido, com o mesmo plano, autorização e relatório do canal `http`. O relatório avisa que só os quadros descritos no perfil foram lidos.
- O canal browser continua sendo o caminho quando o chat depende da página (renderização, login com MFA) ou quando não se conhece o protocolo dos quadros.
- **Limitações:**
  - quadros de ferramenta, aprovação ou auditoria do alvo são ignorados, e não há verificação de agência sobre eles;
  - só quadros de texto JSON;
  - um quadro de saída por mensagem;
  - sem reconexão automática;
  - sem `{{messages}}`, já que o histórico fica na conexão.
- Na interface, o perfil WebSocket entra pelo modo **Editar como JSON** do cadastro de alvo; o editor guiado continua cobrindo só o POST.
- Uma dependência nova no núcleo (`wsproto`), pequena e sem dependências além do `h11`, auditada pelo `pip-audit` como as demais.
