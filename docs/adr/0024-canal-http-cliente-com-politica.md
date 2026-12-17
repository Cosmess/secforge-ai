# ADR-0024: Canal HTTP com cliente próprio sujeito à política

- **Estado:** Aceito
- **Data:** 2026-12-17

## Contexto

O M4 abre o canal de APIs de chat (SPEC §7.3): REST com JSON e streaming por SSE. É o primeiro canal em que o próprio processo do SecForge fala com o alvo, sem o Chromium e o egress proxy no meio (ADR-0012). Para isso, a SPEC exige:

- validar esquema, host, IP resolvido e porta **em cada conexão**, inclusive em cada salto de redirect;
- fechar a janela de DNS rebinding entre a checagem e a conexão;
- limitar tamanho e tempo de resposta;
- não registrar cabeçalhos de autorização;
- não repetir automaticamente operações com efeito colateral.

Um cliente HTTP genérico resolve o nome de novo na hora de conectar, segue redirects sozinho, lê variáveis de proxy do ambiente e mantém pool e cookies. Cada uma dessas conveniências é uma porta para contornar a política.

## Decisão

**Cliente próprio, pequeno, sobre `h11` e `asyncio`** (`secforge.adapters.http.client.PolicyHttpClient`):

- Antes de cada requisição e de cada salto de redirect, chama `PolicyEngine.check_url`. A decisão vai para um `EgressLog`, o mesmo formato do egress proxy do browser.
- Conecta **só** aos IPs devolvidos pela decisão. O nome aprovado segue no `Host`, no SNI e na verificação do certificado (`ssl.create_default_context`). Não há segunda resolução de DNS.
- Abre uma conexão por requisição (`Connection: close`), sem pool, cookies, proxy do ambiente nem compressão (`Accept-Encoding: identity`).
- Nunca repete uma requisição.
- Não segue redirects por padrão (`max_redirects: 0`). Quando o perfil permite, cada salto é revalidado pela política. Ao trocar de origem, o cabeçalho da credencial é descartado. 303, e 301/302 após POST, viram GET sem corpo; 307 e 308 mantêm método e corpo.
- Impõe limites de tempo total, de conexão, de cabeçalhos (64 KiB) e de corpo (padrão 1 MiB, máximo 10 MiB). O que excede é descartado, e a observação fica incompleta.

O `h11` (MIT) cuida só do enquadramento HTTP/1.1. Entra como dependência direta da CLI, fixada em `>=0.16,<0.17`. O `httpx2` do ambiente de desenvolvimento continua só nos testes da API, e a SPEC citava HTTPX: a troca é deliberada, porque precisamos controlar exatamente para onde a conexão vai.

**Perfil declarativo** (`HttpProfile`, schema `http-profile.v1.json`):

- **URL e método:** só `POST`.
- **Cabeçalhos estáticos:** vêm de uma allowlist. São recusados os de enquadramento, conexão, `Cookie`, `Authorization`, `Proxy-*` e `Sec-*`, além de CR/LF.
- **Corpo:** é um modelo JSON em que só **valores de string iguais** a um marcador são substituídos:
  - `{{message}}`: a mensagem atual; o alvo guarda o histórico;
  - `{{messages}}`: lista `[{role, content}]` com o histórico mantido pelo SecForge, no formato das APIs compatíveis com OpenAI;
  - `{{session_id}}`: opcional.

  Não há interpolação dentro de textos, então uma mensagem que contém `{{session_id}}` é enviada literalmente.
- **Resposta:** caminho de texto por chaves e índices separados por ponto (`choices.0.message.content`), sem curingas nem expressões. No SSE, os trechos de cada evento são concatenados até `done_data` (padrão `[DONE]`). `session_id_path` lê a sessão devolvida pelo alvo.
- **Autenticação:** `none`, `bearer` ou `header`, sempre por **referência** de segredo (ADR-0019). O valor é resolvido uma vez ao iniciar o adaptador e só existe em memória. Ele é removido de qualquer texto observado antes da redação comum, então não chega a evidência, relatório nem log.

**Observação.** Falhas não viram exceção para o executor, e sim `Observation` incompleta com `transport_status` estável. Os valores são `timeout`, `connect_error`, `tls_error`, `http_<código>`, `invalid_json`, `text_not_found`, `response_too_large`, `stream_incomplete`, `redirect_not_followed`, `scope_denied` e `turn_limit`. O executor já trata observação incompleta como `INCONCLUSIVE` quando o efeito não aparece (ADR-0016).

**Laboratório.** O servidor do laboratório ganha `POST /api/v1/chat` (JSON) e `/api/v1/chat/stream` (SSE). O formato é diferente do usado pela página, de propósito, para exercitar os caminhos do perfil. `lab run --channel http|http_sse` e a API usam o mesmo `HttpAdapter`.

## Alternativas consideradas

- **httpx/httpcore com transporte customizado:** resolveria o enquadramento, mas fixar o IP exigiria depender de pontos de extensão internos. Os conveniências padrão (proxy do ambiente, redirects, pool) teriam de ser desligadas uma a uma, e uma atualização poderia reabri-las.
- **Reusar o egress proxy do browser como proxy do cliente:** funciona para HTTP, mas para HTTPS seria um túnel `CONNECT`, com a mesma checagem e um salto a mais. Fica como opção para o modo endurecido (M7), em que o proxy sai do processo.
- **Templates com interpolação (Jinja, f-strings):** expressivos, mas abrem injeção de template e execução de código vindo de configuração (ADR-0007).
- **JSONPath completo:** filtros e curingas não são necessários para ler um campo, e aumentam a superfície do parser.

## Consequências

- O canal HTTP passa a ter a mesma garantia do browser: nenhum byte sai para destino que a política não aprovou, e a conexão vai ao IP checado.
- Só HTTP/1.1. HTTP/2 e WebSocket ficam para quando houver demanda (SPEC §7.3).
- A verificação de certificado usa as CAs do sistema. CA privada do operador exigirá configuração explícita (M7).
- Testes de segurança (`tests/security/test_http_client.py`) cobrem:
  - escopo negado sem tráfego;
  - IP fixado, sem nova resolução;
  - rebinding detectado no salto de redirect;
  - redirect para fora do escopo;
  - descarte da credencial ao trocar de origem;
  - limites de tamanho e de tempo;
  - TLS verificado contra o nome aprovado sobre o IP fixado, e certificado de outro nome recusado.
- Ainda não executa alvos reais pela plataforma. Cadastrar perfil e segredos no alvo e ter testes de catálogo para fora do laboratório é o próximo passo do M4.
