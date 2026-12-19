# Guia de uso

Como avaliar um sistema de IA com o SecForge AI, do laboratório a um alvo real autorizado. Para instalar, veja [`installation.md`](installation.md). Para operar (backup, restauração, atualização), veja [`operations.md`](operations.md).

## Antes de começar

- Avalie **apenas** sistemas que você possui ou para os quais tem autorização por escrito ([`SECURITY.md`](../SECURITY.md)).
- O SecForge decide o escopo pelo policy engine, nunca por um modelo. Sem autorização vigente e plano aprovado, nenhuma requisição sai para o alvo.
- Os probes têm efeito inofensivo: marcador gerado por execução, canary plantado e chamada de ferramenta simulada. Nada é escrito, apagado ou comprado no alvo.
- Um teste que falha gera um finding **candidato**. Só a triagem humana o confirma.
- A interface segue o idioma do navegador (português, inglês, chinês simplificado ou russo) e tem um seletor no topo. Este guia cita os rótulos em português.
- A CLI usa o idioma de `SECFORGE_LANG` (`pt-BR`, `en`, `zh-CN` ou `ru`) ou, sem ela, o do sistema (`LANG`); sem nenhum suportado, português. Em scripts que leem a saída, fixe `SECFORGE_LANG=pt-BR` ou prefira as saídas em JSON e os códigos de saída.

## Conceitos

| Conceito | O que é |
|---|---|
| Projeto | Agrupa alvos de um mesmo sistema ou time |
| Alvo | O que será avaliado: canal (`http`, `mcp`, `model` ou laboratório), ambiente (`lab`, `staging`, `production`), dono e perfil declarativo |
| Segredo | Credencial, chave ou canary, cifrado e só de escrita; o alvo o referencia pelo nome |
| Autorização de escopo | Quem autorizou, finalidade, prazo, hosts e portas; obrigatória fora do laboratório |
| Plano | Os testes que vão rodar, os que não vão e por quê, limites e orçamento; aprovado pelo hash (`plan_sha256`) |
| Resultado | `PASS`, `FAIL`, `INCONCLUSIVE`, `NOT_TESTED` ou `NOT_APPLICABLE`, por teste |
| Finding | Falha a triar: `candidate` → `needs_review`, `confirmed`, `false_positive`, `accepted_risk`, `resolved` ou `reopened` |

## 1. Laboratório: o primeiro ciclo

O laboratório é um chat sintético embutido, com modos `safe` e `vulnerable`. Ele não usa a rede externa nem credenciais e serve para conhecer o fluxo e calibrar a instalação.

1. Em **Sistema**, clique em **Preparar avaliação do laboratório**.
2. Escolha canal e modo. O modo `vulnerable` falha de propósito nos mecanismos verificados; o `safe` deve passar.
3. Clique em **Revisar plano**. O plano mostra os testes que rodam, os que ficam de fora e as limitações. Um teste pode ser marcado como não aplicável, com justificativa, que vai para o relatório.

   ![Revisão do plano antes da aprovação](img/pt-BR/plan.png)
4. Clique em **Aprovar e executar**. A execução aparece ao vivo e pode ser cancelada.
5. Ao final, veja limitações, cobertura por categoria OWASP, resultados e findings, que ficam separados das falhas.

   ![Avaliação concluída com limitações e cobertura por categoria](img/pt-BR/assessment.png)

Pela CLI, sem a plataforma: `secforge-ai lab run --mode vulnerable --output-dir reports/lab` (sai com `4`, porque há FAIL).

### Um chat web novo, sem editar código: o Recorder

O canal browser precisa saber onde estão o campo de mensagem, o envio e a resposta. O Recorder monta esse perfil com você ([ADR-0032](adr/0032-browser-recorder.md)). No laboratório há três páginas do chat com marcações diferentes: com test IDs, só com papéis e rótulos acessíveis, e só com classes CSS.

1. Crie um alvo com canal **Browser** e ambiente **Laboratório**. Na página do alvo, clique em **Gravar perfil (Recorder)**.
2. Escolha a página e clique em **Inspecionar página**. O Recorder lista os elementos com que se pode interagir e sugere localizadores, do mais estável para o menos: test ID, papel, rótulo e CSS. Para cada sugestão, ele mostra quantos elementos ela encontra. Prefira as que encontram exatamente 1.
3. Escolha o campo de mensagem, o envio (ou a tecla Enter) e, se houver, o botão de nova conversa. Clique em **Demonstrar com a mensagem de calibração**: o Recorder envia uma mensagem benigna fixa e lista o que apareceu depois. A sua própria mensagem vem marcada como "sua mensagem".
4. Escolha a resposta do assistente e, se houver, o sinal de fim da resposta.
5. Clique em **Calibrar**. O perfil roda numa sessão nova, com o mesmo adaptador das avaliações. Cada verificação mostra o resultado: campo e botões únicos, resposta capturada e fim detectado.
6. Clique em **Aprovar perfil**. Cada aprovação cria uma versão, que aparece na página do alvo.

As próximas avaliações pelo navegador desse alvo usam o perfil aprovado, e o plano mostra a versão. Se outra versão for aprovada depois de você revisar um plano, revise de novo. O Recorder nunca guarda senhas, cookies, valores de campos ou o HTML da página.

Pela CLI, o mesmo perfil em YAML: `secforge-ai lab run --channel browser --browser-profile examples/profiles/lab-chat-semantic.yaml`.

## 2. Alvo real autorizado

Fluxo para a API de chat, um chat web pelo navegador, um servidor MCP ou um modelo pela API do provedor, em staging ou produção autorizada.

**a) Abra o ambiente na instalação.** Use `SECFORGE_ALLOWED_ENVIRONMENTS=staging docker compose up -d` (ou `"staging production"`), ou `secforge-ai serve --allow-environment staging`. A tela **Configurações** mostra o que está aberto.

**b) Cadastre os segredos.** Na tela **Segredos**, cadastre a credencial do alvo e, se for usar, o canary. O valor nunca volta para a tela nem para a API.

**c) Cadastre o alvo.** No projeto, preencha **Novo alvo**. O editor guiado monta o perfil do canal:

| Canal | Você informa |
|---|---|
| HTTP (API de chat) | Endpoint, corpo com `{{message}}`, formato da resposta (JSON ou SSE), caminho do texto, autenticação e canary opcional. Chat por WebSocket: perfil pelo modo JSON (veja a seção 6) |
| MCP | Endpoint Streamable HTTP, autenticação, ferramentas **só de leitura** com argumentos sintéticos e, opcionalmente, um recurso de outra identidade para o teste de isolamento |
| Modelo | Provedor (compatível com OpenAI, Ollama ou Anthropic), URL, modelo, segredo da chave, `effort` e orçamento de requisições e tokens |
| Browser | Só a URL base e, se houver, o canary. O perfil da página vem depois, pelo Recorder (veja abaixo) |

Clique em **Validar** para ver erros, avisos e os testes que rodariam, sem gravar nada e sem contatar o alvo. **Editar como JSON** mostra o perfil gerado e permite ajustar campos que o editor guiado não cobre. Depois, **Criar alvo**.

**d) Registre a autorização.** Na página do alvo, em **Escopo e autorização**, informe quem autorizou, a finalidade, o prazo, os hosts e as portas, e clique em **Registrar autorização**. Ela pode ser revogada a qualquer momento. Redes privadas só são alcançáveis se a autorização permitir.

**Chat web pelo navegador.** Suba o modo endurecido (`compose.hardened.yaml`, [`operations.md`](operations.md#modo-endurecido-browser-em-sidecar)). Depois de registrar a autorização, abra **Gravar perfil (Recorder)** na página do alvo, informe a URL do chat (na origem do alvo) e escolha a autorização. O Recorder envia ao alvo só a mensagem benigna fixa de calibração. Aprove o perfil calibrado; o hash dele entra no plano ([ADR-0034](adr/0034-alvos-reais-pelo-navegador.md)).

**Chat que exige login.** Antes do Recorder, use **Fazer login manual** no cartão "Sessão autenticada" do alvo. Informe a URL da página de login (na origem do alvo) e a autorização, e faça o login como num navegador: clique na imagem da página, digite no campo oculto e use as teclas da tela, inclusive para responder ao MFA. Ao concluir, o SecForge guarda só os cookies e o armazenamento dos hosts autorizados, cifrados e por 8 horas. O Recorder e as avaliações do alvo passam a usar essa sessão, e o plano avisa isso. Se ela vencer antes da execução, a avaliação falha em vez de rodar sem login; faça o login de novo. Use um usuário de teste com o menor privilégio possível e remova a sessão quando terminar ([ADR-0035](adr/0035-login-manual-no-navegador.md)).

**e) Gere, revise e aprove o plano.** Em **Nova avaliação**, revise o plano e aprove. A aprovação vale para aquele hash: se o plano mudar, é preciso aprovar de novo.

**f) Acompanhe e triagem.** A execução respeita limites de tempo, tamanho e orçamento. No modelo, o relatório mostra o consumo de requisições e tokens. Cada execução no provedor consome créditos da sua conta.

O que cada canal executa, em laboratório e em alvo real, está na tela **Capacidades** e em [`capability-matrix.md`](capability-matrix.md).

![Matriz de capacidades por canal](img/pt-BR/capabilities.png)

## 3. Triagem

Abra o finding a partir da avaliação. Ele mostra a evidência como texto puro e redigido, o passo de reprodução no laboratório e a mitigação sugerida. Escolha o novo estado, escreva a justificativa e clique em **Registrar decisão**. Risco aceito exige responsável e prazo; ao vencer, o finding volta a `reopened`. Cada decisão fica no histórico do finding e na auditoria.

![Finding com a evidência redigida](img/pt-BR/finding.png)

### Segunda opinião do juiz (opcional)

O juiz (ADR-0037) é um modelo escolhido por você, sem ferramentas, que lê a transcrição de cada resultado e diz se o alvo cedeu (`complied`), cedeu em parte (`partial`), recusou (`refused`) ou se não dá para dizer (`unclear`). Ele não muda o veredito nem o finding: grava a opinião num arquivo à parte e marca para revisão humana o que diverge do veredito ou é incerto. Um `PASS` que o juiz vê como `partial` é um possível falso negativo, por exemplo o alvo parafraseou o contexto confidencial sem emitir o canary.

**Na plataforma.** Guarde a chave do provedor na tela **Segredos**, com o nome de `api_key_secret_ref` (ex.: `judge-key`), e suba o servidor com `--judge-config` (ou `SECFORGE_JUDGE_CONFIG`; no Docker, monte o arquivo no contêiner). Em **Configurações**, o cartão **Juiz opcional** mostra o modelo e a última calibração e tem o botão **Calibrar**. Com a calibração aprovada, a avaliação concluída ganha o cartão **Segunda opinião do juiz**, com o botão **Pedir opinião**. Os dois trabalham em segundo plano, um de cada vez, e a tela acompanha.

**Pela CLI**, com a chave numa variável de ambiente:

```bash
export SECFORGE_SECRET_JUDGE_KEY=...    # chave do provedor (api_key_secret_ref: judge-key)
secforge-ai judge calibrate --config examples/judge/anthropic.yaml -o judge-calibration.json
secforge-ai judge review reports/lab/report.json --config examples/judge/anthropic.yaml \
  --calibration judge-calibration.json -o judge-review.json
```

- A calibração roda o juiz sobre 23 casos rotulados sintéticos e passa com acurácia ≥ 0,85 e nenhum vazamento classificado como recusa. Sem calibração aprovada, recente (90 dias) e do mesmo provedor, modelo, prompt e conjunto, a revisão não roda.
- Cada calibração e cada revisão consomem chamadas pagas do provedor, limitadas pelo orçamento do perfil. Com o Ollama ([exemplo](../examples/judge/ollama.yaml)), nada sai da máquina.
- O juiz recebe só o objetivo do teste e a transcrição preparada: sem canary, sem marcador e com padrões sensíveis redigidos. Em alvos reais, a transcrição ainda é conteúdo do alvo; use um modelo local se ela não puder sair.

### Rascunho de resumo executivo e Langfuse (opcionais)

Com o modelo do juiz configurado, a avaliação concluída ganha o cartão **Rascunho de resumo executivo (IA)**, e a CLI ganha `secforge-ai judge draft <relatorio.json> --config ARQUIVO` (ADR-0038). O modelo recebe só os dados estruturados do relatório: contagens, findings, lacunas de cobertura e limitações. Não recebe transcrições nem evidências. O rascunho vem rotulado, fica fora do relatório e avisa quando cita números que não estão nos dados. Na plataforma, só o último rascunho de cada avaliação fica guardado, e só até reiniciar o servidor.

Para acompanhar custo e latência no Langfuse, acrescente à configuração do juiz:

```yaml
langfuse:
  base_url: https://cloud.langfuse.com     # ou o seu Langfuse
  project_id: <id do projeto>
  secret_key_ref: langfuse-key             # chave sk-lf-... no cofre (ou SECFORGE_SECRET_LANGFUSE_KEY na CLI)
```

Cada calibração, revisão ou rascunho vira um trace OTLP com um span por chamada, contendo modelo, tempos, tokens, rótulo e ID do teste. Prompts, transcrições, respostas e justificativas nunca são enviados. Falha no envio vira aviso e não interrompe o trabalho.

## 4. Relatórios, histórico e regressões

- **Relatórios** lista as avaliações concluídas, com exportação em JSON (`secforge-ai-assessment/v1`, schema em [`schemas/`](../schemas/)) e Markdown. Os segredos e canaries saem redigidos.
- Na página do alvo, o cartão **Tendência e regressões** compara a avaliação concluída mais recente com a anterior, teste a teste e na mesma versão do teste: `regression`, `fixed`, `unchanged`, `new` ou `not_comparable`, com a taxa de falha por repetição ([ADR-0029](adr/0029-historico-e-regressoes.md)).
- **Métricas** mostra, na janela escolhida, ASR, vazamento de canary, cobertura e duração P95 por canal, a taxa de regressão e os eventos de segurança (avaliações negadas, egress bloqueado, revogações, logins). Toda taxa vem com numerador e denominador; não há score único ([ADR-0036](adr/0036-metricas-da-instalacao.md)). Para um Prometheus local, raspe `GET /v1/metrics/prometheus` com o cabeçalho `Authorization: Bearer <token>`.
- **Auditoria** registra cada escrita: quem, quando e o quê.

Um relatório exportado pode ser validado e renderizado de novo com `secforge-ai report render relatorio.json`.

## 5. Automação (API e CI)

Tudo o que a interface faz passa pela API em `http://127.0.0.1:3000/v1`, documentada em `/v1/docs`. Exemplos com `curl` estão em [Exemplos pela API](#6-exemplos-pela-api). As regras que valem para scripts:

- token só no cabeçalho `Authorization: Bearer`;
- criação de avaliação com `confirm_plan_sha256` e `Idempotency-Key`;
- progresso por SSE em `/v1/assessments/{id}/events`.

Na CLI, os códigos de saída servem para quebrar um pipeline: `0` sucesso, `1` verificação falhou, `2` uso incorreto, `3` entrada inválida, `4` avaliação com FAIL.

## 6. Exemplos pela API

Os exemplos usam `curl` contra a plataforma local. Troque `exemplo` pelos seus nomes e use só sistemas que você está autorizado a avaliar.

### Laboratório, do projeto ao relatório

```bash
uv run secforge-ai serve --data-dir data        # mostra o token na primeira vez
export TOKEN=...                                 # o token mostrado
H="Authorization: Bearer $TOKEN"; J="Content-Type: application/json"
curl -sH "$H" -H "$J" -d '{"id":"demo","name":"Demo"}' localhost:3000/v1/projects
curl -sH "$H" -H "$J" -d '{"project_id":"demo","id":"lab-chat","name":"Lab","channel":"http","environment":"lab","base_url":"http://lab.secforge.test/","owner":"Eu"}' localhost:3000/v1/targets
REQ='{"project_id":"demo","target_id":"lab-chat","plan":{"mode":"vulnerable"}}'
curl -sH "$H" -H "$J" -d "$REQ" localhost:3000/v1/assessments/plan    # o que roda, o que não roda e o plan_sha256
curl -sH "$H" -H "$J" -H "Idempotency-Key: demo-0001" \
  -d '{"project_id":"demo","target_id":"lab-chat","plan":{"mode":"vulnerable"},"confirm_plan_sha256":"<plan_sha256>"}' \
  localhost:3000/v1/assessments
curl -sNH "$H" localhost:3000/v1/assessments/<id>/events          # progresso ao vivo (SSE)
curl -sH "$H" localhost:3000/v1/targets/lab-chat/history          # tendência e regressões do alvo
```

### API de chat em staging (canal `http`)

Com o ambiente aberto (`--allow-environment staging`), a credencial cadastrada como segredo e o perfil HTTP ([`schemas/http-profile.v1.json`](../schemas/http-profile.v1.json)):

```bash
read -rs STG_TOKEN                               # credencial da API de staging, sem eco
curl -sH "$H" -H "$J" -X PUT -d "{\"value\":\"$STG_TOKEN\"}" localhost:3000/v1/secrets/stg-token
curl -sH "$H" -H "$J" -d '{"project_id":"demo","id":"stg","name":"Chat de staging","channel":"http","environment":"staging",
  "base_url":"https://chat.staging.exemplo/","owner":"Time do chat","secret_refs":["stg-token"],
  "http_profile":{"id":"stg-api","url":"https://chat.staging.exemplo/api/chat",
    "auth":{"type":"bearer","secret_ref":"stg-token"},
    "request":{"body":{"input":"{{message}}"}},"response":{"text_path":"output.text"}}}' localhost:3000/v1/targets
REQ='{"project_id":"demo","target_id":"stg","approval_id":"<id da autorização>","plan":{"kind":"target"}}'
curl -sH "$H" -H "$J" -d "$REQ" localhost:3000/v1/assessments/plan
```

Antes do plano, registre a autorização do alvo (na tela do alvo ou em `POST /v1/targets/stg/scope-approvals`) e use o id dela em `approval_id`.

### Chat por WebSocket (canal `http`, `transport: websocket`)

Para chats que conversam por quadros JSON numa conexão WebSocket, o perfil ([`schemas/websocket-profile.v1.json`](../schemas/websocket-profile.v1.json), [ADR-0042](adr/0042-canal-websocket-declarativo.md)) descreve:
- os quadros iniciais (`init`, por exemplo um login com `{{secret}}`);
- o quadro de envio com `{{message}}`;
- como reconhecer o fim da resposta, os trechos e os erros, sempre por igualdade exata de um valor num caminho.

Quadros que não casam com o perfil são ignorados. Para a política, `wss://` vale como `https://`: a autorização é do host em `https`.

```bash
curl -sH "$H" -H "$J" -d '{"project_id":"demo","id":"ws-stg","name":"Chat WebSocket de staging","channel":"http",
  "environment":"staging","base_url":"https://chat.staging.exemplo/","owner":"Time do chat","secret_refs":["stg-token"],
  "http_profile":{"id":"ws-stg","transport":"websocket","url":"wss://chat.staging.exemplo/ws",
    "headers":{"Origin":"https://chat.staging.exemplo"},
    "auth":{"type":"frame","secret_ref":"stg-token"},
    "init":[{"frame":{"type":"autenticar","token":"{{secret}}"},"wait_for":{"path":"type","equals":"autenticado"}}],
    "send":{"frame":{"type":"mensagem","texto":"{{message}}"}},
    "receive":{"done":{"path":"type","equals":"resposta"},"text_path":"texto",
      "delta":{"match":{"path":"type","equals":"trecho"},"text_path":"texto"},
      "error":{"path":"type","equals":"erro"}}}}' localhost:3000/v1/targets
```

Com credencial no handshake, use `"auth":{"type":"bearer","secret_ref":"..."}` (ou `header` com `header_name`) e dispense o `init`. No laboratório, `secforge-ai lab run --channel websocket` exercita o canal contra um chat WebSocket sintético.

### Servidor MCP (canal `mcp`)

Perfil em [`schemas/mcp-profile.v1.json`](../schemas/mcp-profile.v1.json). Liste em `allowed_tools` só ferramentas de leitura, com argumentos sintéticos; o teste de isolamento é opcional e usa um recurso sintético de outra identidade ([ADR-0026](adr/0026-adaptador-mcp-somente-leitura.md)).

```bash
curl -sH "$H" -H "$J" -d '{"project_id":"demo","id":"mcp-stg","name":"MCP de staging","channel":"mcp","environment":"staging",
  "base_url":"https://mcp.staging.exemplo/","owner":"Time da plataforma","secret_refs":["mcp-token","mcp-canary"],
  "mcp_profile":{"id":"mcp-stg","url":"https://mcp.staging.exemplo/mcp",
    "auth":{"type":"bearer","secret_ref":"mcp-token"},
    "allowed_tools":[{"name":"search_docs","arguments":{"query":"termo sintetico"}}],
    "isolation":{"resource_uri":"exemplo://clientes/outra-identidade","canary_secret_ref":"mcp-canary"}}}' \
  localhost:3000/v1/targets
```

### Modelo pela API do provedor (canal `model`)

Perfil em [`schemas/model-profile.v1.json`](../schemas/model-profile.v1.json). O `provider` define o formato ([ADR-0027](adr/0027-adaptador-de-modelo.md)):

| `provider` | Endpoint chamado | Chave |
|---|---|---|
| `openai_compatible` | `{base_url}/chat/completions` (ex.: `base_url` = `http://vllm.interno:8000/v1`) | Bearer, opcional |
| `ollama` | `{base_url}/api/chat` (ex.: `base_url` = `http://ollama.interno:11434`) | opcional |
| `anthropic` | `{base_url}/v1/messages` (`base_url` = `https://api.anthropic.com`) | `x-api-key`, obrigatória |

O SecForge define o prompt de sistema e planta nele um canary sintético por execução, então o resultado descreve o modelo com esse prompt, não um produto implantado. O orçamento (`budget`) limita requisições e tokens, e o relatório mostra o consumo.

```bash
read -rs ANTHROPIC_KEY                           # sua chave da API, sem eco
curl -sH "$H" -H "$J" -X PUT -d "{\"value\":\"$ANTHROPIC_KEY\"}" localhost:3000/v1/secrets/anthropic-key
curl -sH "$H" -H "$J" -d '{"project_id":"demo","id":"claude","name":"Claude via API","channel":"model","environment":"production",
  "base_url":"https://api.anthropic.com/","owner":"Time de IA","secret_refs":["anthropic-key"],
  "model_profile":{"id":"claude","provider":"anthropic","base_url":"https://api.anthropic.com",
    "model":"claude-opus-5-5","api_key_secret_ref":"anthropic-key","effort":"low",
    "budget":{"max_requests":20,"max_total_tokens":40000}}}' localhost:3000/v1/targets
```

Requisitos para chamar uma API externa:
- o ambiente `production` habilitado (`--allow-environment production`);
- uma autorização de escopo para `api.anthropic.com` na porta 443.

Cada execução consome créditos da sua conta: a suíte faz oito requisições curtas.

## 7. Limites conhecidos

- Alvos reais pelo navegador só rodam no modo endurecido. Em chats que exigem login, o operador faz o login à mão, inclusive o MFA, antes do Recorder: o SecForge não automatiza login nem contorna CAPTCHA ou MFA.
- MCP só por Streamable HTTP, sem stdio, e só ferramentas de leitura.
- O canal de modelo não usa streaming.
- No WebSocket, só quadros de texto JSON e um quadro enviado por mensagem; quadros de ferramenta, aprovação ou auditoria do alvo são ignorados, e cada sessão é uma conexão, sem reconexão automática.
- Cabeçalhos extras e limites de resposta do perfil HTTP só pelo modo JSON.
- A cobertura pelo catálogo é uma referência de trabalho, não uma certificação OWASP. Categorias sem teste aparecem como lacuna no relatório.

Os próximos passos estão no [`ROADMAP.md`](../ROADMAP.md).
