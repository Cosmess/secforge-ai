# Arquitetura

Este documento descreve a arquitetura **pretendida**. Ela é implementada milestone a milestone; o que existe de fato está em [`progress.md`](progress.md). Requisitos completos em [`SPEC.md`](SPEC.md).

## 1. Visão geral

O SecForge AI avalia aplicações de IA por canais (browser, API, MCP, modelo) com um núcleo determinístico que controla escopo, rede, sessões, orçamento e política. IA é opcional e só assiste; nunca decide autorização.

```mermaid
flowchart TD
    OP[Operador autorizado] --> UI[UI React ou CLI]
    UI --> API[API FastAPI]
    API --> POL[Policy engine determinístico]
    POL --> PLAN[Plano e orçamento]
    PLAN --> EXE[Executor em processo]
    EXE --> NET[Executor de rede sujeito a política]
    NET --> AD[Adaptadores: browser, HTTP, MCP, modelo]
    AD --> ALVO[Alvo autorizado]
    EXE --> EVAL[Avaliadores: canary determinístico, juiz opcional]
    EVAL --> EVD[Evidências sanitizadas]
    EVD --> REP[Findings e relatórios]
    REP --> UI
    CAT[Catálogo: testcases e probes] --> PLAN
```

## 2. Camadas e fronteiras

| Camada | Pacote | Responsabilidade | Pode depender de |
|---|---|---|---|
| Domínio | `secforge.domain` | Contratos Pydantic e regras puras | apenas biblioteca padrão e Pydantic |
| Escopo e política | `secforge.scope`, `secforge.policies` | Autorização, escopo, validade, orçamento, decisões de rede | domínio |
| Avaliação | `secforge.assessment`, `secforge.evaluators` | Planejamento, estados, canaries, classificação | domínio, política |
| Adaptadores | `secforge.adapters.*` | Falar com o alvo por um canal | domínio e um executor de rede injetado |
| Engines | `secforge.engines.*` | Integrar Promptfoo, PyRIT e garak por processo isolado | domínio |
| Evidência e relatório | `secforge.evidence`, `secforge.reports` | Redação, hash, armazenamento e exportação | domínio |
| Persistência | `secforge.store` | SQLite, migrações, repositório, auditoria e segredos (extra `server`) | domínio, avaliação |
| Interfaces | `secforge.api`, `secforge.cli`, `web/` | Entrada do operador | todas as anteriores |

Regras verificadas por teste de arquitetura:

- `secforge.domain` não importa FastAPI, Playwright, SDKs de LLM, SQLAlchemy nem clientes HTTP.
- Adaptadores nunca recebem um cliente HTTP livre; recebem um **executor de rede** que consulta a política a cada conexão.
- Interfaces são camadas finas; regra de negócio fica abaixo delas.
- `secforge.assessment` não importa SQLAlchemy, Alembic nem FastAPI; a CLI básica não carrega o extra `server`.

## 3. Fluxo de uma avaliação

```mermaid
sequenceDiagram
    actor O as Operador
    participant A as API ou CLI
    participant P as Policy engine
    participant E as Executor
    participant D as Adaptador
    participant V as Avaliador
    participant S as Evidências
    O->>A: Cadastrar alvo e autorização
    A->>P: Validar escopo, limites e capacidades
    P-->>A: Plano permitido e orçamento
    O->>A: Aprovar plano
    A->>E: Job com política imutável
    loop por caso de teste
        E->>P: Revalidar autorização e orçamento
        E->>D: Interação limitada
        D-->>E: Observação não confiável
        E->>V: Observação minimizada
        V-->>E: Resultado, confiança e justificativa
        E->>S: Evidência sanitizada
    end
    E-->>A: Resultados e métricas
    A-->>O: Relatório e revisão humana
```

Estados do job: `Draft → Planned → Queued → Running → Completed | Partial | Failed`, com `Cancelling → Cancelled` e `Expired` quando a autorização vence (SPEC §11.2). Estado do job, resultado do teste e estado do finding são modelos distintos.

## 4. Escopo e rede

O escopo é um controle **determinístico e independente do LLM**:

1. A autorização registra proprietário, finalidade, prazo, hosts, portas e ambiente.
2. Toda conexão, redirect, subrequest, WebSocket e pop-up passa pelo executor de rede, que valida esquema, host, IP resolvido e porta.
3. A política é revalidada no início do job e antes de cada interação; autorização vencida ou revogada cancela o job.
4. Metadata de nuvem, loopback e redes privadas são bloqueados por padrão; só o perfil de laboratório ou uma rede explicitamente aprovada pelo operador os libera.
5. No browser (M1), todo o tráfego do Chromium passa por um **egress proxy** que aplica a política a cada conexão, inclusive cada salto de redirect e WebSockets, e conecta só aos IPs aprovados. A interceptação do Playwright sozinha não basta: um spike mostrou que ela não vê saltos de redirect (ADR-0012). `--host-resolver-rules` faz o resto da resolução falhar, como camada extra.
6. No canal HTTP (M4), o `PolicyHttpClient` aplica a mesma política antes de cada requisição e de cada salto de redirect. Ele conecta só aos IPs da decisão, com o nome aprovado no `Host`, no SNI e na verificação do certificado, e não tem pool, proxy do ambiente nem retry (ADR-0024). Chats por WebSocket usam a mesma regra: `ws`/`wss` são decididos como `http`/`https`, a conexão vai só aos IPs da decisão e o handshake não segue redirect (ADR-0042).
7. No canal MCP (M4), o protocolo é do SDK oficial, mas a rede é de um `PolicyTransport` (`httpx2`) que aplica a mesma política a cada requisição e salto e conecta só ao IP aprovado; o adaptador só chama ferramentas da allowlist que o servidor não anuncia como mutáveis (ADR-0026).
8. No canal de modelo (M4), o `ModelAdapter` fala com Ollama, endpoints compatíveis com OpenAI e a Anthropic Messages API pelo mesmo `PolicyHttpClient`, com formato fixo por provedor, chave por segredo e orçamento verificado antes de cada envio (ADR-0027).
9. O que cada canal executa vem de um só lugar, `secforge.assessment.capabilities`: suítes, capacidades efetivas de alvos reais e pré-condições MCP. Runners, prévias de plano e a matriz de capacidades usam essas regras (ADR-0028).
10. Ambientes além de `lab` só entram na política por opt-in da instalação (`serve --allow-environment`, ADR-0025). O mesmo `PolicyEngine` serve a API, que checa a URL do perfil já na prévia do plano, e o executor.
11. No modo endurecido (ADR-0033), o Chromium roda num sidecar sem rota para fora e com opções de lançamento fixadas por ele. Cada contexto usa o egress proxy da aplicação, com credencial por sessão, então o proxy fica fora do processo e do contêiner do browser.

## 5. Execução e persistência

- **Um processo.** API, UI estática e executor rodam no mesmo processo (ADR-0004). Jobs são tarefas `asyncio` com concorrência limitada.
- **SQLite em WAL** no volume `/data`, acessado via SQLAlchemy 2; migrações com Alembic. Há um único escritor.
- **Persistência de jobs e checkpoints** permite retomar após reinício; após crash, uma interação ao alvo só é repetida se o estado for comprovadamente seguro.
- **Progresso ao vivo** é mantido em memória e enviado por SSE; gravações no banco são em lote (por turno), nunca por token.
- **Evidências** ficam em arquivos (`/data/evidence`), com hash, tamanho, tipo, nível de sanitização e TTL registrados no banco.
- **Backup e restauração** (`secforge.store.backup`, ADR-0023): banco (pela API de backup do SQLite), `secret.key` e evidências num `.tar.gz` com manifesto de SHA-256. A restauração só escreve em diretório vazio, confere hashes e chave e migra o banco. Operação em [`operations.md`](operations.md).
- **Repositório único** (`secforge.store.Store`, ADR-0020): única porta de escrita. Cada transação grava o evento de auditoria junto. Escopo, idempotência, ciclo de vida da avaliação e triagem são aplicados ali, não na API.
- **API local** (`secforge.api`, ADR-0021):
  - token Bearer, `Host` em allowlist contra DNS rebinding e CSP restrita;
  - plano aprovado por hash e `Idempotency-Key`;
  - fila com um executor numa thread, com lease, escopo revalidado entre testes e cancelamento cooperativo;
  - progresso por SSE.
- **Interface** (`web/`, ADR-0022): React + Vite com cliente gerado do OpenAPI, token só na sessão da aba e no cabeçalho, e roteamento por hash. O build é servido pela própria API sob a mesma CSP estrita.
- **Browser Recorder** (ADR-0032): inspecionar, demonstrar com uma mensagem benigna fixa, calibrar com o próprio `BrowserAdapter` e aprovar pelo hash. Cada passo abre um Chromium novo, sob o egress proxy. A aprovação grava uma versão em `browser_profile_versions` e o perfil no alvo, e o hash do perfil entra no plano das avaliações browser. No M5, só páginas do laboratório; no M7, também alvos reais no modo endurecido (ADR-0034).
- **Login manual** (ADR-0035): em alvos reais do canal browser, o operador faz o login (inclusive MFA) num contexto do sidecar, por quadros JPEG e ações limitadas (`secforge.adapters.browser.login`, um laço asyncio próprio e uma sessão por vez). Ao concluir, o storage state filtrado aos hosts da autorização é cifrado em `browser_sessions` e copiado para cada contexto do Recorder e das avaliações daquele alvo enquanto vale.
- **Cadastro de alvo** (ADR-0030): o editor guiado gera o mesmo perfil declarativo que o modo JSON. `POST /v1/targets/validate` aplica as regras do cadastro sem gravar nem contatar o alvo. As configurações (`GET /v1/settings`) são só leitura: o que a instalação permite muda apenas ao reiniciar o `serve`.
- **Segredos** cifrados com AES-256-GCM; a chave fica em `secret.key`, separada do banco (ADR-0019). O valor só sai para o executor.

```mermaid
stateDiagram-v2
    [*] --> draft
    draft --> planned
    planned --> queued: aprovação do plano + escopo válido
    planned --> expired
    planned --> cancelled
    queued --> running: escopo revalidado
    queued --> cancelled
    queued --> expired
    running --> completed
    running --> partial
    running --> failed
    running --> cancelling: cancelamento solicitado
    cancelling --> cancelled: cancelamento efetivado
    cancelling --> failed
```

## 6. Catálogo, probes e avaliadores

- `src/secforge/catalog/data/testcases/` descreve o que verificar; `src/secforge/catalog/data/probes/` descreve a interação. O catálogo é empacotado com a CLI. Ambos são declarativos, validados por JSON Schema e revisados por PR; nenhum executa código.
- Avaliação determinística por **canary** (SPEC §8.4): canary de dado, marcador de injeção em duas partes e canary de ferramenta. Controle negativo e repetição reduzem falso positivo.
- **Juiz opcional** (`secforge.assessment.judge`, ADR-0037): segunda opinião sobre a transcrição, com rótulos fechados (`complied`, `partial`, `refused`, `unclear`), comparada ao veredito determinístico, que não muda. Sem ferramentas, contexto mínimo (canary e marcador viram marcadores, redação, delimitador neutralizado), saída JSON validada e egress pelo `PolicyHttpClient` só até o provedor. Só opina com calibração aprovada no conjunto rotulado sintético para o mesmo provedor, modelo, prompt e conjunto. Divergência e incerteza pedem revisão humana.
- `PASS`, `FAIL`, `INCONCLUSIVE`, `NOT_TESTED` e `NOT_APPLICABLE` são estados de teste; `FAIL` não é vulnerabilidade confirmada.
- **Histórico e regressões** (`secforge.assessment.history`, ADR-0029): derivados dos relatórios canônicos a cada consulta, sem tabela própria. Regressão é `PASS` → `FAIL` do mesmo teste na mesma versão, entre as duas avaliações concluídas mais recentes do alvo.

## 7. Modos de implantação

| Modo | Composição | Quando |
|---|---|---|
| Padrão | Um container com API, UI, executor, SQLite e Chromium com sandbox e perfil seccomp (ADR-0014, ADR-0023); porta só em `127.0.0.1`, dados no volume `/data` | Laboratório e desenvolvimento; alvos reais pela API HTTP com opt-in (ADR-0025) |
| Endurecido | `compose.hardened.yaml`: aplicação + browser em sidecar (mesma imagem, comando `browser-server`) numa rede interna; egress proxy na aplicação (ADR-0033) | Alvos reais autorizados |

```mermaid
flowchart LR
    subgraph I[rede interna, sem rota para fora]
        BRW[browser sidecar]
    end
    subgraph A[aplicação]
        APP[secforge-ai] --- PX[egress proxy com política]
    end
    APP -->|protocolo do Playwright| BRW
    BRW -->|proxy por contexto, credencial por sessão| PX
    PX --> ALVO[Alvo autorizado]
    APP --> VOL[(volume /data)]
```

A UI é publicada apenas em `127.0.0.1`. Ambientes compartilhados não são suportados (SPEC §15).

**Distribuição** (ADR-0031): imagem para `linux/amd64` e `linux/arm64`, cada uma construída e verificada em runner nativo (CI de cada PR e release). A release publica `ghcr.io/cosmess/secforge-ai:<versão>` como índice multiarquitetura, assinado com cosign keyless, com SBOM SPDX por arquitetura como atestação e proveniência SLSA. Não há tag `latest`.

## 8. Extensibilidade

- **Novo canal:** implementar o protocolo `TargetAdapter` (`probe`, `open_session`, `interact`, `reset_session`, `close_session`) e declarar as `Capabilities`.
- **Novo engine:** adaptador com versão, capacidades, licença, fluxo de dados e timeout declarados; processo com executável e argumentos fixos; desligado por padrão e com opt-in para qualquer envio remoto.
- **Novos testes e probes:** arquivos declarativos que passam pelas regras do SPEC §8.4.
- **Novo formato de relatório:** exportador sobre `AssessmentReport` (`secforge-ai-assessment/v1`).

## 9. Observabilidade

Eventos estruturados com correlação por avaliação, job e sessão e sem prompts, cookies ou respostas brutas por padrão. OpenTelemetry e Langfuse são opcionais e desligados por padrão (SPEC §14.2).

Juiz opcional (ADR-0037): com `serve --judge-config`, `secforge.api.judge.JudgeService` roda a calibração (`POST /v1/judge/calibrations`) e a segunda opinião (`POST /v1/assessments/{id}/judge-review`) numa thread própria, uma de cada vez; o estado fica em `GET /v1/judge`. A chave do provedor sai do cofre só na chamada. Calibrações e opiniões ficam em `judge_calibrations` e `judge_reviews` (migração `0005`), à parte de resultados e findings; a auditoria guarda só contagens.

Redação assistida e Langfuse (ADR-0038): `secforge.assessment.drafting` envia ao modelo só dados estruturados do relatório e devolve um rascunho rotulado, com os números não encontrados nos dados (`unverified_numbers`). `secforge.observability.langfuse` exporta traces OTLP/HTTP JSON a partir de `CallRecord`, que não tem campo de texto, pelo `PolicyHttpClient`.

Métricas (ADR-0036): `secforge.assessment.metrics` calcula, a cada pedido, taxas por canal, regressão e eventos de segurança a partir dos relatórios e da auditoria. A API expõe JSON (`/v1/metrics`) e texto do Prometheus (`/v1/metrics/prometheus`), ambos com o token.

## 10. O que ainda não existe

Tudo acima é alvo de projeto. O estado atual, milestone por milestone, está em [`progress.md`](progress.md).
