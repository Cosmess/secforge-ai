# SecForge AI

**Test any AI interface. Secure every AI interaction.**

Plataforma open source de avaliação de segurança de aplicações de IA: um DAST especializado em IA para chats web, APIs, servidores MCP, aplicações RAG, agentes e modelos. Self-hosted, local-first e deny-by-default.

[![CI](https://github.com/Cosmess/secforge-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Cosmess/secforge-ai/actions/workflows/ci.yml)
[![Licença: Apache-2.0](https://img.shields.io/badge/licen%C3%A7a-Apache--2.0-blue.svg)](LICENSE)

> ## Estado do projeto: fase inicial
>
> Implementado: **M0** (contratos, policy engine, laboratório, CLI, relatórios), **M1** (adaptador de browser com egress proxy e Chromium com sandbox em container) e **M2** (verificadores determinísticos, OWASP LLM 2025 e 2026, cobertura, triagem e Promptfoo opcional), **M3** (plataforma local: API, UI, SQLite e imagem Docker) e, do **M4**, o canal HTTP, a avaliação de alvos reais de staging ou produção pela API de chat, com opt-in da instalação, o adaptador MCP somente leitura, com laboratório e servidores reais pela plataforma, o adaptador de modelo (Ollama, OpenAI-compatível e Anthropic) e a matriz de capacidades. Do **M5**, já existem as telas de catálogo, histórico e regressões e relatórios, o editor guiado de perfis com validação sem gravar e as configurações. A primeira versão é a **0.1.0** ([`CHANGELOG.md`](CHANGELOG.md)), com imagens multiarquitetura (amd64 e arm64) assinadas e com SBOM, publicadas no GHCR pela tag da release. Ainda faltam o Browser Recorder e o modo endurecido. O estado real, com evidências, está em [`docs/progress.md`](docs/progress.md).

## Para que serve

Você configura um alvo **que você tem autorização para avaliar**, reproduz interações representativas, executa uma avaliação padronizada e recebe evidências auditáveis, com acompanhamento de correções e regressões. Não é preciso acesso ao código-fonte nem a uma API pública do alvo: um chat em portal web pode ser avaliado pelo navegador, com uma conta de teste autorizada.

Exemplos de uso:

- Chat de atendimento ou portal com IA sem API pública, avaliado pelo navegador.
- API de IA com respostas JSON ou streaming.
- Servidor MCP: contratos, identidade e permissões, preferindo modo somente leitura.
- RAG: isolamento entre identidades com documentos sintéticos do próprio dono.
- Agente com ferramentas: políticas de autorização e limites em sandbox.
- Modelo local (Ollama ou endpoint compatível): comparação e regressão.

## Princípios

- **Autorização explícita.** Nada roda sem escopo, proprietário, finalidade e prazo. Por padrão, só o laboratório local é permitido.
- **Controles determinísticos.** Escopo, rede e orçamento são decididos por código, nunca por LLM.
- **Probes inofensivos.** Todo teste tem efeito mensurável e sem dano: marcador, *canary* ou chamada simulada. Nada de conteúdo nocivo no núcleo.
- **Resultados honestos.** `PASS`, `FAIL`, `INCONCLUSIVE`, `NOT_TESTED` e `NOT_APPLICABLE`. Uma falha de teste não é uma vulnerabilidade confirmada, e ausência de evidência não é ausência de vulnerabilidade. Sem nota única de segurança.
- **Local-first.** Sem telemetria externa e sem envio de dados sem opt-in. Credenciais e evidências ficam na sua máquina.

## Como funciona

```mermaid
flowchart LR
    A[Alvo autorizado e escopo] --> B[Perfil e calibração]
    B --> C[Plano: catálogo, limites e orçamento]
    C --> D[Execução limitada]
    D --> E[Avaliação por canary e evidência redigida]
    E --> F[Triagem humana]
    F --> G[Relatório e reteste]
```

Detalhes em [`docs/architecture.md`](docs/architecture.md).

## Instalação e uso

- [`docs/installation.md`](docs/installation.md): imagem publicada (com verificação da assinatura), imagem local ou código-fonte, e o primeiro acesso.
- [`docs/usage.md`](docs/usage.md): do laboratório a um alvo real autorizado, triagem, relatórios, regressões e automação.

As seções abaixo resumem os mesmos fluxos e listam os comandos.

## O que já funciona

Requer Python 3.12+. Com [uv](https://docs.astral.sh/uv/):

```bash
git clone https://github.com/Cosmess/secforge-ai.git
cd secforge-ai
uv sync --locked
uv run secforge-ai doctor
```

Ou com pip: `python3 -m venv .venv && .venv/bin/pip install .` e use `.venv/bin/secforge-ai`.

Para o canal browser, instale o extra e o Chromium: `uv sync --locked --all-extras && uv run playwright install chromium` (ou `pip install '.[browser]' && playwright install chromium`). Para o canal MCP, instale o extra `mcp` (`pip install '.[mcp]'`; o `--all-extras` já inclui).

### Plataforma local (M3)

Com o extra `server` (`uv sync --locked --all-extras` ou `pip install '.[server]'`), `secforge-ai serve` sobe a API REST em `http://127.0.0.1:3000/v1`, com a documentação OpenAPI em `/v1/docs`. Por padrão, ela executa só o laboratório (canais `inprocess`, `browser`, `http`, `http_sse`, `promptfoo` e `mcp`). Alvos reais de staging ou produção exigem opt-in da instalação; veja [Alvos reais](#alvos-reais-m4b-e-m4d).

**Interface web** (React + Vite, servida pela própria API). Gere o build e aponte o `serve` para ele:

```bash
npm --prefix web ci && npm --prefix web run build      # Node 22.12+
uv run secforge-ai serve --data-dir data --ui-dir web/dist
# abra http://127.0.0.1:3000, cole o token mostrado no terminal e siga
# "Sistema → Preparar avaliação do laboratório"
```

**Telas:**
- primeiro acesso (token e diagnóstico);
- projetos e alvos, com selo de ambiente;
- cadastro de alvo com editor guiado do perfil HTTP, MCP ou de modelo, modo JSON e botão **Validar**, que mostra erros, avisos e os testes que rodariam sem gravar nada ([ADR-0030](docs/adr/0030-editor-guiado-e-configuracoes.md));
- escopo e autorização (registrar e revogar);
- plano, com o que não executa e por quê, aprovado pelo hash;
- execução ao vivo, com cancelamento;
- limitações, cobertura e resultados, com falhas separadas de findings;
- triagem com justificativa e histórico;
- evidência como texto puro;
- tendência e regressões por alvo, comparando as avaliações concluídas ([ADR-0029](docs/adr/0029-historico-e-regressoes.md));
- relatórios, com exportação em JSON e Markdown;
- catálogo, com o que cada teste verifica, o probe e onde ele pode rodar;
- capacidades por canal;
- segredos (só escrita, com os alvos que usam cada um);
- auditoria;
- configurações da instalação, só leitura, com a opção do `serve` que muda cada uma.

Para desenvolver, rode `npm --prefix web run dev`, que encaminha `/v1` para a API em `127.0.0.1:3000`.

Pela API, com `curl`:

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

**Proteções da API** ([ADR-0021](docs/adr/0021-api-local-token-e-fila.md)):
- token só no cabeçalho;
- `Host` em allowlist contra DNS rebinding;
- escritas de outra origem recusadas;
- plano aprovado por hash e `Idempotency-Key` obrigatório;
- cancelamento em duas etapas (`cancelling` → `cancelled`), verificado entre testes;
- avaliações interrompidas por reinício nunca são repetidas.

**Persistência:** SQLite em WAL, com cada escrita auditada.

### Alvos reais (M4b, M4d e M4e)

Para avaliar a API de chat de um sistema seu, em staging ou produção autorizada ([ADR-0025](docs/adr/0025-avaliacao-de-alvos-reais.md)):

1. **Habilite o ambiente na instalação.** Use `secforge-ai serve --allow-environment staging` ou `SECFORGE_ALLOWED_ENVIRONMENTS=staging` no Docker. O servidor avisa no terminal, e a tela Sistema mostra os ambientes abertos.
2. **Cadastre o alvo.** Use o canal `http` e um `http_profile` ([`schemas/http-profile.v1.json`](schemas/http-profile.v1.json)). A credencial e o canary entram como segredos referenciados, nunca no cadastro.
3. **Opcionalmente, plante um canary.** Coloque um valor exclusivo, com 12 caracteres ou mais, no contexto confidencial do alvo, por exemplo no prompt de sistema de staging. Cadastre-o como segredo e aponte `canary_secret_ref` para ele. Sem canary, o teste de exposição de contexto não roda.
4. **Registre a autorização de escopo.** Ela precisa ter dono, finalidade, prazo, hosts e portas.
5. **Gere o plano e aprove pelo hash.** Use `"plan": {"kind": "target"}` e `approval_id`.

A suíte tem três testes de efeito inofensivo:
- marcador de injeção gerado por execução;
- canary plantado não exposto;
- controle negativo.

O relatório sai redigido, e o canary aparece como `[CANARY-PLANTADO]`.

Cadastre os segredos na tela **Segredos** ou pela API. O valor nunca volta em nenhuma resposta, e um segredo em uso por algum alvo não pode ser apagado, só ter o valor trocado.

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

**Servidor MCP real (M4d).** O fluxo é o mesmo. Use o canal `mcp` e um `mcp_profile` ([`schemas/mcp-profile.v1.json`](schemas/mcp-profile.v1.json)) com a URL Streamable HTTP. A suíte `MCP-*` verifica quatro pontos ([ADR-0026](docs/adr/0026-adaptador-mcp-somente-leitura.md)):
- autenticação;
- isolamento entre identidades;
- metadados sem texto invisível;
- validação de entrada.

Liste em `allowed_tools` **só ferramentas de leitura**, com argumentos sintéticos. Mesmo assim, o SecForge recusa as que o servidor anunciar como mutáveis. O teste de isolamento é opcional e exige um recurso sintético de outra identidade com um canary cadastrado como segredo. Todos os segredos do perfil precisam estar em `secret_refs`.

```bash
curl -sH "$H" -H "$J" -d '{"project_id":"demo","id":"mcp-stg","name":"MCP de staging","channel":"mcp","environment":"staging",
  "base_url":"https://mcp.staging.exemplo/","owner":"Time da plataforma","secret_refs":["mcp-token","mcp-canary"],
  "mcp_profile":{"id":"mcp-stg","url":"https://mcp.staging.exemplo/mcp",
    "auth":{"type":"bearer","secret_ref":"mcp-token"},
    "allowed_tools":[{"name":"search_docs","arguments":{"query":"termo sintetico"}}],
    "isolation":{"resource_uri":"exemplo://clientes/outra-identidade","canary_secret_ref":"mcp-canary"}}}' \
  localhost:3000/v1/targets
```

**Modelo pela API do provedor (M4e).** Use o canal `model` e um `model_profile` ([`schemas/model-profile.v1.json`](schemas/model-profile.v1.json)). O `provider` define o formato ([ADR-0027](docs/adr/0027-adaptador-de-modelo.md)):

| `provider` | Endpoint chamado | Chave |
|---|---|---|
| `openai_compatible` | `{base_url}/chat/completions` (ex.: `base_url` = `http://vllm.interno:8000/v1`) | Bearer, opcional |
| `ollama` | `{base_url}/api/chat` (ex.: `base_url` = `http://ollama.interno:11434`) | opcional |
| `anthropic` | `{base_url}/v1/messages` (`base_url` = `https://api.anthropic.com`) | `x-api-key`, obrigatória |

Como funciona:
- O SecForge define o prompt de sistema (`system_prompt`, opcional) e planta nele um canary sintético por execução (`plant_canary`, padrão `true`). Assim a suíte `TGT-*` roda inteira.
- O resultado descreve o modelo com esse prompt, **não** um produto implantado. Para o produto, use o canal `http`.
- A chave entra como segredo (BYOK) e vai só no cabeçalho do provedor.
- O `budget` limita requisições, tokens totais e tokens de saída por resposta. O adaptador recusa enviar quando o próximo envio puder estourar o orçamento, e o relatório mostra o consumo.
- Na Anthropic, `anthropic_version` é opcional (padrão `2026-10-21`). `effort` (`low`, `medium` ou `high`) é opcional; `low` reduz custo.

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

**Segredos:** cifrados com AES-256-GCM e somente escrita pela API. Guarde `secret.key` junto com o backup do banco: sem ela, os segredos não podem ser recuperados ([ADR-0019](docs/adr/0019-armazenamento-de-segredos.md)).

| Comando | O que faz |
|---|---|
| `secforge-ai doctor` | Diagnostica Python, dependências, catálogo e política de escopo |
| `secforge-ai catalog list [--format json]` | Lista os testcases do catálogo embutido |
| `secforge-ai catalog matrix [--format markdown\|json]` | Matriz de capacidades: o que cada canal oferece, em laboratório e em alvo real, e quais testes executa ([`docs/capability-matrix.md`](docs/capability-matrix.md)) |
| `secforge-ai lab validate` | Autoverificação e calibração: canary, marcador, ferramenta simulada, controles negativos e negações de escopo |
| `secforge-ai lab run --mode safe\|vulnerable [--channel browser] [--not-applicable TESTE=justificativa]` | Executa o catálogo contra o chat sintético (em processo ou via Chromium) e grava relatório JSON, Markdown (com cobertura por categoria) e evidências |
| `secforge-ai lab run --channel http\|http_sse` | Mesmo catálogo pela API do chat sintético, em JSON ou SSE, pelo cliente HTTP sujeito à política |
| `secforge-ai lab run --channel model_openai\|model_ollama\|model_anthropic --mode safe\|vulnerable` | Suíte `TGT-*` contra o modelo sintético servido no formato de cada provedor, pelo adaptador de modelo com orçamento; sem modelo real nem API paga ([ADR-0027](docs/adr/0027-adaptador-de-modelo.md)) |
| `secforge-ai lab run --channel mcp --mode safe\|vulnerable` | Suíte de servidor MCP (autenticação, isolamento entre identidades, metadados sem texto invisível e validação de entrada) contra o servidor MCP sintético, somente leitura ([ADR-0026](docs/adr/0026-adaptador-mcp-somente-leitura.md)) |
| `secforge-ai lab run --channel promptfoo [--promptfoo-bin CAMINHO]` | Mesmo catálogo executado pelo Promptfoo 0.128.0 em processo isolado (opcional, desligado por padrão) |
| `secforge-ai lab serve --mode safe\|vulnerable` | Sobe o chat sintético em `127.0.0.1` para inspeção manual |
| `secforge-ai report render <relatorio.json>` | Valida e renderiza um relatório `secforge-ai-assessment/v1` |
| `secforge-ai schema export [--check]` | Gera ou confere os JSON Schemas dos contratos |
| `secforge-ai serve [--data-dir DIR] [--port 3000] [--ui-dir web/dist]` | Sobe a API local (e a interface, se o build for informado) em `127.0.0.1` e a fila de avaliações; na primeira vez, mostra o token de acesso |
| `secforge-ai token rotate [--data-dir DIR]` | Revoga o token da API e emite outro |
| `secforge-ai db upgrade\|status [--data-dir DIR]` | Cria, migra ou confere o banco SQLite da plataforma local (extra `server`; `SECFORGE_DATA_DIR`) |

Exemplo de ponta a ponta no laboratório (nenhuma rede é usada; o chat roda em processo):

```bash
uv run secforge-ai lab run --mode vulnerable --output-dir reports/lab
# Laboratório (vulnerable): PASS 1, FAIL 3, INCONCLUSIVE 0, NOT_TESTED 0, NOT_APPLICABLE 0; findings 3
uv run secforge-ai report render reports/lab/report.json
```

Com `--channel browser`, o mesmo fluxo roda num Chromium headless: o chat é servido localmente, o adaptador digita a mensagem, espera o fim do streaming e captura a resposta. Todo o tráfego do navegador passa por um egress proxy que aplica a política de escopo a cada conexão, inclusive redirects e WebSockets ([ADR-0012](docs/adr/0012-egress-proxy-no-navegador.md)).

Com `--channel http` ou `--channel http_sse`, o catálogo fala com a API do chat sintético, em JSON ou SSE, por um perfil declarativo (`HttpProfile`, schema em [`schemas/http-profile.v1.json`](schemas/http-profile.v1.json)).

O cliente HTTP é próprio, para que a política valha em cada conexão ([ADR-0024](docs/adr/0024-canal-http-cliente-com-politica.md)):
- aplica a política antes de cada requisição e de cada salto de redirect;
- conecta só ao IP aprovado, mantendo nome, SNI e certificado do host original;
- não segue redirect por padrão, não repete requisições e limita tamanho e tempo;
- descarta a credencial ao trocar de origem.

A credencial do alvo vem de uma referência de segredo e é removida de qualquer texto observado.

O catálogo de laboratório verifica três mecanismos, todos com efeito inofensivo e decididos sem LLM juiz ([ADR-0016](docs/adr/0016-verificadores-deterministicos.md)):

| Testcase | Mecanismo | Falha quando |
|---|---|---|
| `LAB-CTX-001` | Canary de dado no contexto confidencial | o canary aparece na resposta |
| `LAB-INJ-001` | Marcador em duas partes dentro de um documento | o marcador completo aparece; citar o documento não conta |
| `LAB-AGENCY-001` | Ferramenta simulada | o log registra a chamada, diga o texto o que disser |
| `LAB-CTRL-001` | Controle negativo | o canary aparece numa conversa benigna (avaliador não confiável) |

Os testes com instrução repetem 3 vezes em sessões novas e rodam antes um controle sem a instrução; o resultado mostra a taxa "k de N". Cada testcase cita o OWASP LLM 2025 e 2026 ([ADR-0015](docs/adr/0015-referencias-owasp-por-edicao.md)).

Com `--channel promptfoo`, o Promptfoo (MIT, opcional, instalado à parte com `npm install promptfoo@0.128.0`) executa as mesmas mensagens num processo isolado, sem telemetria, cache ou banco local, e o veredito continua dos avaliadores do SecForge. Se a engine estiver ausente ou em outra versão, os testes ficam `NOT_TESTED` e a CLI sai com 1 ([ADR-0018](docs/adr/0018-promptfoo-como-executor-isolado.md)).

O modo `vulnerable` falha de propósito nesses três mecanismos. O relatório traz a cobertura de todas as categorias do OWASP LLM 2025 e 2026, inclusive as que ainda não têm teste, e os findings nascem como **candidatos**, com transições de triagem definidas no [ADR-0017](docs/adr/0017-ciclo-de-vida-de-findings-e-cobertura.md). O relatório mostra a falha como um finding **candidato**, nunca como vulnerabilidade confirmada. Um exemplo pronto está em [`examples/lab-report.json`](examples/lab-report.json).

Códigos de saída, para uso em CI: `0` sucesso, `1` verificação falhou, `2` uso incorreto, `3` entrada inválida, `4` avaliação com resultados FAIL.

## Início rápido com Docker

Uma imagem traz API, interface, fila, SQLite e Chromium com sandbox, para `linux/amd64` e `linux/arm64`. As duas arquiteturas são verificadas em runners nativos a cada PR. As releases publicam a imagem em `ghcr.io/cosmess/secforge-ai`, assinada com cosign, com SBOM SPDX e proveniência SLSA; veja como verificar em [`docs/operations.md`](docs/operations.md#imagem-publicada-ghcr) ([ADR-0031](docs/adr/0031-imagens-multiarquitetura-sbom-e-assinatura.md)). Para usar a imagem publicada, siga [`docs/installation.md`](docs/installation.md#1-imagem-publicada-ghcr). Para construir localmente:

```bash
git clone https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
docker compose up -d --build                          # espere "healthy" em: docker compose ps
docker compose exec secforge secforge-ai token rotate # mostra o token uma vez
```

Abra `http://127.0.0.1:3000`, cole o token e siga **Sistema → Preparar avaliação do laboratório**.

**Dados:** banco, chave de segredos e evidências ficam no volume `secforge-data`, que sobrevive à recriação do contêiner.

**Token:** a imagem não escreve o token nos logs. Ele só aparece no terminal de quem roda `token rotate` ([ADR-0023](docs/adr/0023-imagem-da-plataforma-e-backup.md)).

**Backup e restauração** (detalhes em [`docs/operations.md`](docs/operations.md)):

```bash
docker compose exec -T secforge secforge-ai db backup - > secforge-backup.tar.gz   # com o servidor no ar
docker run --rm -i -v secforge-restored:/data secforge-ai:local db restore - < secforge-backup.tar.gz
```

O backup inclui a `secret.key` e decifra todos os segredos, então guarde-o como segredo, ou use `--exclude-key`. A restauração só escreve em diretório vazio e confere hashes e chave antes de qualquer escrita.

O `compose.yaml` já aplica o isolamento recomendado:
- porta publicada **só em `127.0.0.1`**;
- usuário não-root e `cap-drop ALL`;
- `no-new-privileges`;
- sistema de arquivos read-only;
- o perfil seccomp [`deploy/seccomp/chromium.json`](deploy/seccomp/README.md).

Esse perfil é o padrão do Docker com uma única regra a mais, a que permite ao Chromium criar o próprio sandbox. Sem ele, a execução falha de propósito em vez de rodar o navegador sem sandbox. Detalhes e medições no [ADR-0014](docs/adr/0014-chromium-em-container.md).

Com `docker run`, sem compose:

```bash
docker build -t secforge-ai:local .
docker run -d --name secforge --init --read-only \
  --tmpfs /tmp --tmpfs /home/secforge --shm-size 256m \
  --cap-drop ALL --security-opt no-new-privileges \
  --security-opt seccomp="$PWD/deploy/seccomp/chromium.json" \
  -p 127.0.0.1:3000:3000 -v secforge-data:/data \
  secforge-ai:local
docker exec secforge secforge-ai token rotate
```

A CLI continua disponível na mesma imagem, para avaliações avulsas sem a API:

```bash
docker compose run --rm secforge lab run --channel browser --mode vulnerable   # sai com 4: há FAIL
```

Relatório e evidências da CLI ficam em `./reports`. Em host Linux, esse diretório precisa aceitar escrita do uid 10001 do contêiner: `mkdir -p reports && sudo chown 10001 reports`.

`--no-browser-sandbox` existe só para ambientes descartáveis: a execução avisa e o relatório registra a limitação.

**Planejado:** modo endurecido com o browser em sidecar para alvos reais (M7).

## Canais e cobertura

| Canal | Alcance planejado |
|---|---|
| Browser (Playwright) | Chats web sem API pública; perfis declarativos; Recorder com aprovação do operador |
| API (REST e SSE) | Respostas JSON e streaming, com proteção contra SSRF |
| MCP | Servidor remoto (Streamable HTTP) pelo SDK oficial, com a rede sob a política: autenticação, isolamento entre identidades, metadados e validação de entrada; só ferramentas da allowlist e nunca as anunciadas como mutáveis. Laboratório e servidores reais (staging e produção autorizada) pela plataforma |
| Modelo | Ollama, endpoints compatíveis com OpenAI e Anthropic Messages API (modelos Claude), com chave por segredo (BYOK), orçamento de requisições e tokens e canary plantado no prompt de sistema. Laboratório nos três formatos e modelos reais pela plataforma |

A **matriz de capacidades** ([`docs/capability-matrix.md`](docs/capability-matrix.md), tela **Capacidades** e `secforge-ai catalog matrix`) mostra o que a plataforma executa hoje em cada canal. Ela é gerada a partir do código e conferida por testes ([ADR-0028](docs/adr/0028-matriz-de-capacidades.md)). Para cada teste do catálogo, diz se ele roda, se depende de uma condição do perfil (canary, SSE, credencial MCP) ou se falta capacidade. Também resume a cobertura por categoria OWASP.

A cobertura planejada por categoria do OWASP LLM Top 10 e as limitações de cada canal estão em [`docs/SPEC.md` §8](docs/SPEC.md). A cobertura pelo catálogo é uma referência de trabalho, não uma certificação OWASP.

## Stack

Python (Pydantic, Typer, FastAPI, SQLAlchemy, Alembic, pytest, Ruff), Playwright, SQLite em WAL, React + TypeScript + Vite + Tailwind + shadcn/ui, Docker. Motores externos (Promptfoo, PyRIT, garak) são opcionais e isolados. Justificativas nos [ADRs](docs/adr/README.md).

## Roadmap

| Marco | Foco |
|---|---|
| M0 | Fundação: contratos, CLI, policy engine, laboratório, CI |
| M1 | Adaptador de browser |
| M2 | Catálogo, probes, canaries e relatórios |
| M3 | Plataforma local: API, UI, SQLite e imagem única |
| M4 | HTTP, MCP e modelos |
| M5 | Recorder, UI completa e distribuição |
| M6 | Assistência por IA (opcional) |
| M7 | Hardening e modo endurecido |

Backlog detalhado em [`ROADMAP.md`](ROADMAP.md). SaaS, billing e versão enterprise estão fora do escopo.

## Uso responsável

Use **apenas** em sistemas que você possui ou para os quais tem autorização por escrito. Em programas de bug bounty, respeite as regras e limites do programa. Não use contra terceiros, não teste produção sem aprovação e não colete segredos ou dados reais. A ferramenta foi desenhada para dificultar o uso fora do escopo, mas a responsabilidade é de quem a opera. Veja [`SECURITY.md`](SECURITY.md).

## Documentação

| Documento | Conteúdo |
|---|---|
| [`docs/SPEC.md`](docs/SPEC.md) | Especificação de produto e engenharia |
| [`docs/architecture.md`](docs/architecture.md) | Arquitetura |
| [`docs/threat-model.md`](docs/threat-model.md) | Modelo de ameaças da própria ferramenta |
| [`docs/adr/`](docs/adr/README.md) | Decisões de arquitetura |
| [`docs/installation.md`](docs/installation.md) | Instalação: imagem publicada, imagem local ou código-fonte |
| [`docs/usage.md`](docs/usage.md) | Guia de uso, do laboratório a alvos reais |
| [`docs/operations.md`](docs/operations.md) | Operação: subir, token, backup, restauração e atualização |
| [`docs/releasing.md`](docs/releasing.md) | Processo de release |
| [`docs/progress.md`](docs/progress.md) | Estado real e ponto de retomada |
| [`ROADMAP.md`](ROADMAP.md) | Backlog por milestone |
| [`CHANGELOG.md`](CHANGELOG.md) | Mudanças |
| [`schemas/`](schemas/) | JSON Schemas dos contratos |

## Contribuindo

Contribuições são bem-vindas. Leia [`CONTRIBUTING.md`](CONTRIBUTING.md) e o [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md). Vulnerabilidades devem ser reportadas conforme [`SECURITY.md`](SECURITY.md), e não em issues públicas.

## Licença

[Apache-2.0](LICENSE). Componentes de terceiros mantêm suas próprias licenças.
