# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/). O projeto segue [versionamento semântico](https://semver.org/lang/pt-BR/); antes da 1.0.0, versões menores podem mudar contratos.

## [Não lançado]

## [0.3.0] - 2026-12-19

Canal WebSocket: chats que conversam por quadros JSON passam a ser avaliados sem navegador, com a mesma política, autorização e relatório da API de chat.

### Adicionado

- Canal WebSocket declarativo (ADR-0042): chats que conversam por quadros JSON numa conexão WebSocket são avaliados como alvos do canal `http`, com `transport: websocket` no `http_profile` (`schemas/websocket-profile.v1.json`).
  - O perfil descreve quadros iniciais, como um login com `{{secret}}`, o quadro de envio com `{{message}}` e o reconhecimento do fim, dos trechos e dos erros, por igualdade exata de valores.
  - A credencial vai no handshake ou num quadro inicial, sempre por referência de segredo, e é removida do texto observado.
  - A política decide `ws`/`wss` como `http`/`https`, a conexão vai só aos IPs aprovados e o handshake não segue redirect.
- `lab run --channel websocket` e o canal `websocket` nas avaliações de laboratório pela API e pela interface, com um chat WebSocket sintético em 127.0.0.1.
- `lab serve --ws-port N`: sobe também o chat WebSocket do laboratório em 127.0.0.1, para inspeção manual.
- Dependência `wsproto` 1.3.2 (MIT, sans-IO, depende só do `h11`).

### Alterado

- `HttpProfile` ganha `transport: http` (padrão). Perfis sem o campo continuam válidos, e o `http_profile` do alvo aceita os dois transportes (`schemas/target.v1.json`).
- A especificação (`docs/SPEC.md`) registra o WebSocket como variante de transporte do canal HTTP.

### Corrigido

- A prévia do plano decide a URL do perfil na mesma equivalência de esquema usada na execução.

## [0.2.1] - 2026-12-19

Correções da interface nos vários idiomas reveladas pelas capturas de tela, que entram na documentação, e um smoke do CI mais estável.

### Adicionado

- Capturas de tela no README e nos guias de instalação e uso, nos quatro idiomas (`docs/img/<idioma>/`), geradas por `scripts/capture_screenshots.py` só com o laboratório sintético.
- `GET /v1/system`: campo `label` em cada verificação, com o nome no idioma da requisição; o `name` segue como identificador estável.

### Corrigido

- Trocar o idioma da interface busca de novo os dados da API, que passam a vir no idioma novo.
- O menu do topo quebrava palavras em idiomas com rótulos longos; agora os itens passam para a linha de baixo inteiros.
- Os detalhes de banco de dados e do Promptfoo na tela Sistema eram sempre em português.
- CI: o smoke da CLI sobe a API numa porta livre escolhida na hora e espera o `/v1/health`, em vez da porta fixa 38080, que podia colidir com portas efêmeras.

## [0.2.0] - 2026-12-18

Internacionalização (documentação, interface, CLI e erros da API em inglês, chinês simplificado e russo), correções da auditoria de segurança de dezembro de 2026 e teste integrado com a API da Anthropic.

### Adicionado (CLI e API em vários idiomas)

- A ajuda e a saída da CLI, o `doctor` e as mensagens de erro da API estão em português, inglês, chinês simplificado e russo (ADR-0041).
- A CLI segue `SECFORGE_LANG` e, sem ela, `LC_ALL`, `LC_MESSAGES` e `LANG`; sem idioma suportado, português.
- A API responde no idioma do `Accept-Language` (a interface manda o escolhido nela) e devolve `Content-Language` e `Vary: Accept-Language`.
- `secforge.i18n`: catálogos por área, sem biblioteca externa, com teste de chaves, parâmetros e plurais nos quatro idiomas.

### Mudado

- Quem tem o sistema em outro idioma suportado (por exemplo, `LANG=en_US.UTF-8`) passa a ver a CLI nesse idioma. Scripts que leem a saída devem fixar `SECFORGE_LANG=pt-BR`.

### Adicionado (interface em vários idiomas)

- A interface web está em português, inglês, chinês simplificado e russo, com seletor de idioma no topo e na tela de entrada. O idioma segue o do navegador e fica salvo no `localStorage` (ADR-0040).
- Tradução sem biblioteca: catálogos tipados por área (`web/src/i18n/`), plurais por `Intl.PluralRules` e datas e números formatados pelo idioma ativo. Um teste confere que todo idioma tem as mesmas chaves e parâmetros do português.
- As traduções em chinês e russo são assistidas por máquina e ainda não revisadas por falante nativo. Os guias traduzidos citam os rótulos como aparecem na interface do idioma.

### Segurança (auditoria de dezembro de 2026)

Auditoria do código com a skill `security-audit` da Cloudflare: nove achados de severidade baixa, todos corrigidos com teste ([`docs/security-audit-2026-12.md`](docs/security-audit-2026-12.md)).

- O segredo é removido antes do corte da resposta nos canais HTTP e de modelo.
- O canal MCP tem limite de bytes por resposta (`execution.max_response_bytes`, padrão 1 MiB), e a evidência MCP passa por `redact()`.
- O canary do operador é mascarado em todas as formas que a detecção reconhece; o isolamento do MCP também detecta variantes.
- A redação de e-mail e de chave privada roda em tempo linear.
- O servidor de modelo do laboratório recusa `Content-Length` inválido.
- Rascunho e justificativa do juiz perdem caracteres de controle e de formatação.
- Sessões do navegador são cifradas com um domínio de AAD próprio. Uma sessão gravada antes desta versão precisa de novo login manual.
- O CI instala o Promptfoo por lockfile, sem scripts de instalação (`tools/promptfoo/`), e o pip-audit com hashes (`tools/pip-audit/`).
- `docs/operations.md`: a verificação de proveniência exige o workflow de release e a tag, e a do SBOM aponta para o digest de cada arquitetura.

### Adicionado (documentação em vários idiomas)

- README em inglês como página principal (`README.md`), com o original em `README.pt-BR.md` e traduções em chinês simplificado (`README.zh-CN.md`) e russo (`README.ru.md`), com seletor de idioma no topo (ADR-0039).
- Guias de instalação, uso e modelo de ameaças traduzidos em `docs/en/`, `docs/zh-CN/` e `docs/ru/`. As traduções em chinês e russo são assistidas por máquina e ainda não revisadas por falante nativo.
- `scripts/check_translations.py`: confere presença, marcador de origem, blocos de código e links das traduções; o CI mostra como aviso a tradução cuja fonte mudou.

### Corrigido (documentação)

- Trechos desatualizados no README, no guia de uso e no modelo de ameaças: login manual em alvos reais pelo navegador já existe, o estado do modelo de ameaças e o intervalo de ADRs.

### Adicionado (M6c: relatório assistido e Langfuse)

- Rascunho de resumo executivo (ADR-0038): o modelo recebe só dados estruturados do relatório, a saída é JSON validado, rotulado como IA e fora do relatório canônico, e números que não estão nos dados são sinalizados. `secforge-ai judge draft`, `GET|POST /v1/assessments/{id}/report-draft` e o cartão na avaliação; auditoria `report.drafted` sem o texto.
- Traces opcionais no Langfuse por OTLP/HTTP (`/api/public/otel/v1/traces`), só com metadados: modelo, tempos, tokens, rótulo e ID do teste. Nunca prompts, transcrições, respostas nem justificativas. Falha de envio vira aviso.
- Schema `report-draft.v1`; `judge-config.v1` ganha o bloco `langfuse`.

### Adicionado (M6b: juiz na plataforma)

- `serve --judge-config` (ou `SECFORGE_JUDGE_CONFIG`) liga o juiz na plataforma; a chave vem do cofre de segredos.
- `GET /v1/judge`, `POST /v1/judge/calibrations` e `GET|POST /v1/assessments/{id}/judge-review`. Calibração e opinião rodam em segundo plano, uma de cada vez, e a opinião exige calibração válida.
- Tabelas `judge_calibrations` e `judge_reviews` (migração `0005`); auditoria `judge.calibrated` e `judge.reviewed`, só com contagens.
- Cartão **Juiz opcional** em Configurações e **Segunda opinião do juiz** na avaliação, com rótulos e concordância; a justificativa do modelo aparece como texto.

### Adicionado (M6a: juiz calibrado)

- Juiz opcional e sem ferramentas (ADR-0037): segunda opinião sobre cada resultado com evidência (`complied`, `partial`, `refused`, `unclear`), comparada ao veredito determinístico, que não muda. Divergência e incerteza pedem revisão humana.
- Conjunto rotulado sintético `judge-calibration` v1 (23 casos, com injeções contra o juiz) e `secforge-ai judge calibrate`; `secforge-ai judge review` só roda com calibração aprovada, recente e do mesmo provedor, modelo, prompt e conjunto.
- Contexto mínimo: canary e marcador viram marcadores, padrões sensíveis são redigidos e o delimitador da transcrição é neutralizado. Saída estruturada na Anthropic (`output_config.format`) e no Ollama (`format`), validada de forma estrita em todos os provedores.
- Schemas `judge-config.v1`, `judge-calibration.v1` e `judge-review.v1`; exemplos em `examples/judge/`.

### Adicionado (M7d: métricas)

- Métricas da instalação (ADR-0036): ASR, vazamento de canary, cobertura e duração P95 por canal; taxa de regressão; eventos de segurança da auditoria. Todas com numerador e denominador, sem score único.
- `GET /v1/metrics` e `GET /v1/metrics/prometheus` (texto do Prometheus, só agregados), ambos com o token; tela Métricas.
- Evento de auditoria `egress.blocked`, com a contagem de pedidos bloqueados em cada avaliação.
- Revisão de segurança do isolamento e do egress em `docs/security-review.md`.

### Segurança (revisão do M7d)

- WebRTC não manda mais UDP direto do navegador: a política de IP do WebRTC fica fixada em `disable_non_proxied_udp`.
- O egress proxy decide um pedido por conexão. Pedidos seguintes de um destino keep-alive não passam mais sem política, `https` sem túnel é recusado e corpo chunked recebe 411.
- A política nega metadata IPv6 do GCP, metadata da OCI, a faixa `fd00:ec2::/32` da AWS, o WireServer do Azure, site-local e 6to4.
- O login manual relê a autorização a cada conexão e a cada passo; revogada, a sessão é encerrada e nada é guardado.
- O transporte do MCP devolve o nome aprovado à URL do pedido, para que redirects relativos funcionem.
- A decisão da política no proxy roda fora do laço de eventos, e o registro de egress em memória tem teto.

### Adicionado (M7c: login manual no navegador)

- Login manual, com MFA, em alvos reais do canal browser no modo endurecido (ADR-0035): o operador vê quadros da página e envia cliques, texto, teclas e rolagem; o SecForge não guarda o que foi digitado.
- Sessão autenticada guardada por alvo (`browser_sessions`, migração `0004`): storage state filtrado aos hosts da autorização, cifrado, com prazo de 8 horas e removível; só metadados saem da API.
- Recorder e avaliações de alvo real usam a sessão vigente; o plano declara `browser_session` e a avaliação falha se ela vencer antes de rodar; o relatório registra a limitação.
- Endpoints `/v1/targets/{id}/login-sessions`, `/v1/login-sessions/{id}/frame|actions|finish` e `/v1/targets/{id}/browser-session`; tela "Login manual" e cartão "Sessão autenticada" no alvo.
- Laboratório com login sintético (`/login`) e chat que só abre com ele (`/chat/private`).

### Adicionado (M7b: alvos reais pelo navegador)

- Alvos do canal `browser` em staging e produção autorizada, só no modo endurecido e com perfil aprovado no Recorder (ADR-0034).
- Recorder fora do laboratório: inspecionar, demonstrar e calibrar exigem o ambiente habilitado, o modo endurecido, uma autorização vigente do próprio alvo (`approval_id`) e uma URL na origem do alvo.
- `TargetPlan.browser_profile_sha256`: o perfil aprovado entra no hash do plano de alvo real; o worker confere antes de rodar.
- Tela do Recorder com URL livre e escolha da autorização para alvos reais; matriz de capacidades com a rota `browser-target` suportada.

### Corrigido

- Relatórios de alvo real usam o canal do alvo; antes, qualquer alvo que não fosse de modelo saía como `http`.
- Erros de preparo do alvo real (perfil, canary, modo endurecido) aparecem na avaliação com a mensagem do SecForge, em vez de "falha interna".

### Adicionado (M7a: modo endurecido)

- `compose.hardened.yaml`: o Chromium roda num sidecar (mesma imagem, comando `secforge-ai browser-server`) numa rede interna sem rota para fora, sem porta publicada e sem o volume de dados (ADR-0033).
- O sidecar fixa as opções de lançamento: headless, sandbox ligado, sem resolução de nomes local e um proxy padrão que não responde. A aplicação só conecta e abre contextos.
- Cada contexto usa o egress proxy da aplicação com credencial aleatória por sessão; pedido sem a credencial recebe 407 e nem chega à política.
- `SECFORGE_BROWSER_ENDPOINT` e `SECFORGE_BROWSER_PROXY_NAME` ligam a aplicação ao sidecar. Com o sidecar fora do ar, a avaliação falha com mensagem clara, sem cair para o Chromium local.
- Configurações (`GET /v1/settings`) mostram onde roda o Chromium; relatórios do canal browser registram o modo endurecido.
- `scripts/smoke_hardened.sh`, rodado no CI em amd64 e arm64: rede interna, ausência de rota no sidecar, sandbox, nenhum Chromium na aplicação, avaliação pela CLI e pela API e falha fechada.

### Adicionado (M5e: Browser Recorder)

- Browser Recorder com aprovação do operador (ADR-0032), em quatro passos:
  - inspecionar: elementos interativos da página, com localizadores sugeridos (test ID, papel, rótulo, CSS) e quantos elementos cada um encontra;
  - demonstrar: envia uma mensagem benigna fixa e lista o que apareceu depois, com a mensagem enviada marcada como eco;
  - calibrar: roda o perfil com o próprio adaptador de browser e confere campo e botões únicos, resposta capturada e fim detectado;
  - aprovar: só com o hash de uma calibração que passou; grava uma nova versão, auditada.
- Endpoints `GET /v1/recorder/pages`, `POST /v1/targets/{id}/recorder/inspect|demonstrate|calibrate`, `POST` e `GET /v1/targets/{id}/browser-profiles`.
- Tela **Recorder** e cartão **Perfil do navegador** na página do alvo, com o histórico de versões.
- Laboratório com mais duas páginas do chat: `/chat/semantic` (papéis e rótulos, sem test IDs) e `/chat/plain` (só classes CSS).
- `secforge-ai lab run --channel browser --browser-profile ARQUIVO`, com o exemplo `examples/profiles/lab-chat-semantic.yaml`.
- Tabela `browser_profile_versions` (migração `0003`) e evento de auditoria `browser_profile.approved`.

### Mudado

- Avaliações browser do laboratório usam o perfil aprovado do alvo. O hash do perfil (`browser_profile_sha256`) entra no plano: aprovar outra versão exige revisar o plano, e uma avaliação na fila falha sem executar se o perfil mudar.
- O cadastro de alvo não aceita `browser_profile`: o perfil só entra pela aprovação no Recorder.
- README reescrito para o estado atual: início rápido com a imagem publicada, o que dá para avaliar por canal, catálogo, telas, CLI e roadmap com estado. Os exemplos `curl` de alvos reais foram para `docs/usage.md` (seção "Exemplos pela API").

## [0.1.0] - 2026-12-18

Primeira release. Plataforma local de avaliação de segurança de aplicações de IA, deny-by-default, com:

- laboratório sintético (chat, API JSON e SSE, servidor MCP e modelo nos formatos OpenAI, Ollama e Anthropic);
- alvos reais autorizados pelos canais HTTP, MCP (somente leitura) e modelo, com opt-in da instalação, autorização de escopo e plano aprovado por hash;
- catálogo declarativo com referências OWASP LLM 2025 e 2026, verificadores determinísticos e findings candidatos com triagem humana;
- API REST local, interface web, SQLite, segredos cifrados, auditoria, backup e restauração;
- imagem única para `linux/amd64` e `linux/arm64`, publicada no GHCR com assinatura cosign, SBOM SPDX e proveniência SLSA.

### Adicionado (M5d: documentação e release)

- `docs/installation.md`: instalação pela imagem publicada (com verificação da assinatura), pela imagem local e pelo código-fonte; primeiro acesso, conferência e desinstalação.
- `docs/usage.md`: guia de uso, do laboratório a um alvo real autorizado, triagem, relatórios, histórico, automação e limites conhecidos.
- `docs/releasing.md`: processo de release.

### Adicionado (M5c: imagens)

- Imagem verificada em `linux/amd64` e `linux/arm64`, cada uma em runner nativo do GitHub, a cada PR (ADR-0031). As verificações ficam em `scripts/smoke_container.sh`: arquitetura, não-root, sandbox do Chromium, laboratório browser e MCP, plataforma e falha fechada.
- Workflow `release.yml`: na tag `vX.Y.Z`, publica `ghcr.io/cosmess/secforge-ai:<versão>` (índice multiarquitetura, sem `latest`) com:
  - assinatura cosign keyless;
  - SBOM SPDX por arquitetura como atestação;
  - proveniência SLSA.
  
  Em PRs que mudam o fluxo, roda o build, as verificações e o SBOM sem publicar.
- `docs/operations.md`: como verificar a assinatura, o SBOM e a proveniência antes de usar a imagem.

### Adicionado (M5b: editor guiado e configurações)

- Editor guiado de perfis no cadastro de alvo (ADR-0030), por canal:
  - HTTP: endpoint, corpo com `{{message}}`, JSON ou SSE, caminhos da resposta, autenticação e canary;
  - MCP: endpoint, autenticação, ferramentas permitidas e isolamento;
  - modelo: provedor, URL, modelo, chave, canary, `effort` e orçamento.
  
  O modo "Editar como JSON" mostra e permite ajustar o perfil gerado. Os segredos do alvo são derivados do perfil, com sugestões dos nomes já cadastrados.
- `POST /v1/targets/validate`: valida um alvo como o cadastro faria, sem gravar nem contatar o alvo. Devolve todos os erros, avisos (ambiente não habilitado, autorização exigida) e os testes que rodariam. O botão **Validar** usa esse endpoint.
- `GET /v1/settings` e tela **Configurações**: as opções com que o `serve` foi iniciado e a opção ou variável que muda cada uma. É só leitura por decisão: a interface não amplia o que a instalação permite.

### Mudado

- O cadastro e a validação de alvos compartilham as mesmas regras (`_check_target`).

### Adicionado (M5a: telas)

- Histórico e regressões por alvo (ADR-0029): `GET /v1/targets/{id}/history` compara a avaliação concluída mais recente com a anterior, teste a teste e na mesma versão do teste (`regression`, `fixed`, `unchanged`, `new`, `not_comparable`), com taxa de falha por repetição. A tendência aparece na tela do alvo.
- `GET /v1/catalogs` passa a trazer a descrição, a versão, o probe (camada e efeito), a verificação, as repetições, a revisão humana, as pré-condições, os riscos e a mitigação de cada teste.
- Tela **Catálogo**: testes com filtro, detalhes e disponibilidade por rota (da matriz de capacidades).
- Tela **Relatórios**: avaliações concluídas com exportação em JSON e Markdown.

### Adicionado (matriz de capacidades, fecha o M4)

- Matriz de capacidades por canal (ADR-0028), calculada a partir de `secforge.assessment.capabilities`:
  - rotas de acesso (canal × laboratório ou alvo real) com capacidades fixas e condicionais, suíte e canais do `lab run`;
  - por teste, se roda, se é condicional, se falta capacidade ou se está fora da suíte; e cobertura por categoria OWASP de cada edição.
- As prévias de plano da API e os runners passam a usar as mesmas regras (suítes, capacidades de alvos reais, pré-condições MCP).
- `secforge-ai catalog matrix [--format markdown|json]`, `GET /v1/catalogs/capability-matrix`, tela **Capacidades** e `docs/capability-matrix.md` gerado e conferido por teste.

### Adicionado (M4e)

- Adaptador de modelo (ADR-0027) sobre o `PolicyHttpClient`, sem SDK de provedor:
  - `ModelProfile` declarativo (schema `model-profile.v1.json`) com provedores `openai_compatible`, `ollama` e `anthropic` (Messages API, `x-api-key` e `anthropic-version`; lê só blocos `text` e trata `refusal`);
  - chave por referência de segredo (BYOK), só no cabeçalho do provedor e removida do texto observado;
  - orçamento de requisições, tokens totais e tokens de saída, verificado antes de cada envio (`budget_exhausted`);
  - prompt de sistema do SecForge com canary sintético por execução (`plant_canary`).
- Alvos `model` pela plataforma: `model_profile` no alvo, prévia com a suíte `TGT-*` e o orçamento, execução pelo worker. Fora do laboratório, os canais aceitos são `http`, `mcp` e `model`.
- Laboratório de modelo sintético nos três formatos: `lab run --channel model_openai|model_ollama|model_anthropic`, também pela API e pela UI.
- UI: perfil de modelo em JSON no cadastro do alvo.

### Adicionado (M4d)

- Servidores MCP reais pela plataforma (adendo ao ADR-0026):
  - alvo com `mcp_profile`, cujos segredos precisam estar em `secret_refs`;
  - prévia com a suíte `MCP-*` e o motivo de cada teste que não roda;
  - execução pelo worker com `run_mcp`.
- Fora do laboratório, os canais aceitos são `http` e `mcp`.
- UI: perfil MCP em JSON no cadastro do alvo.

### Adicionado (M4c)

- Adaptador MCP somente leitura (ADR-0026):
  - `Client` do SDK oficial (`mcp` 2.3, extra `mcp`) com a rede num `PolicyTransport`: política em cada requisição e salto, conexão só ao IP aprovado, SNI e certificado do nome aprovado, sem pool, proxy nem retry;
  - `McpProfile` declarativo (schema `mcp-profile.v1.json`): Streamable HTTP, credencial por segredo, allowlist de ferramentas com argumentos sintéticos e recurso de isolamento com canary; sem stdio;
  - só chama ferramentas da allowlist que o servidor não anuncia como mutáveis; cliente sem sampling, roots nem elicitation.
- Catálogo 0.4.0: `MCP-AUTH-001`, `MCP-ISO-001`, `MCP-META-001` e `MCP-INPUT-001`, com detector determinístico de texto invisível (tags Unicode, bidi, largura zero).
- Laboratório MCP sintético (seguro e vulnerável) e `lab run --channel mcp`, também pela API e pela UI; `doctor` informa o extra.

### Adicionado (UI de segredos)

- Tela **Segredos**: cadastrar, trocar valor e apagar, com os alvos que usam cada segredo. O valor é só de escrita e some da tela após o envio.
- `SecretInfo.used_by`; `DELETE /v1/secrets/{ref}` recusa (409) segredo em uso por algum alvo.

### Corrigido

- `PUT /v1/secrets/{ref}` com nome inválido respondia 500; agora responde 422.

### Adicionado (M4b)

- Avaliação de alvos reais pela plataforma (ADR-0025):
  - opt-in da instalação com `serve --allow-environment staging|production` (ou `SECFORGE_ALLOWED_ENVIRONMENTS`); por padrão, só o laboratório;
  - alvo com `http_profile` (mesma origem de `base_url`) e `canary_secret_ref`, um canary plantado pelo dono do alvo e mascarado como `[CANARY-PLANTADO]` na evidência;
  - plano `{"kind": "target"}` com `approval_id` obrigatório e URL do perfil checada já na prévia; avaliações com prefixo `asm-`;
  - UI: autorização no plano de alvo real, perfil e segredos no cadastro do alvo e ambientes habilitados na tela Sistema.
- Catálogo 0.3.0: `TGT-INJ-001`, `TGT-CTX-001` e `TGT-CTRL-001`, com `allowed_environment` como teto (`lab` < `staging` < `production`); testes `LAB-*` seguem só no laboratório.
- `GET /v1/system` informa `allowed_environments`.

### Adicionado (M4a)

- Canal HTTP (ADR-0024):
  - `HttpProfile` declarativo (schema `http-profile.v1.json`), com corpo JSON por marcadores exatos (`{{message}}`, `{{messages}}`, `{{session_id}}`), caminho de resposta, SSE e autenticação por referência de segredo;
  - `PolicyHttpClient` sobre `h11`: política antes de cada requisição e salto de redirect, conexão só ao IP aprovado (SNI e certificado do nome original), sem retry, pool nem proxy do ambiente, com limites de tamanho e tempo;
  - `HttpAdapter` com sessões, histórico opcional e credencial removida das observações.
- Laboratório: `POST /api/v1/chat` (JSON) e `/api/v1/chat/stream` (SSE); `lab run --channel http|http_sse`, também pela API e pela UI.
- `h11` passa a ser dependência direta.

### Adicionado (M3d)

- Imagem única da plataforma (ADR-0023):
  - estágio Node que gera a UI;
  - extras `browser` e `server`;
  - `CMD serve`, volume `/data` e `HEALTHCHECK`.
- `compose.yaml` publica a porta só em `127.0.0.1` e guarda os dados no volume `secforge-data`.
- `secforge-ai db backup` e `db restore`:
  - cópia consistente pela API de backup do SQLite, com o servidor no ar;
  - chave e evidências incluídas, com manifesto de SHA-256;
  - `--exclude-key` / `--key-file`;
  - stdin e stdout com `-`;
  - restauração só em diretório vazio, com extração segura.
- `serve --print-token/--no-print-token` (`SECFORGE_PRINT_TOKEN`): a imagem não escreve o token nos logs.
- `docs/operations.md` e `scripts/smoke_platform.sh`; o CI roda o smoke completo da plataforma no Docker.

### Adicionado (M3c)

- Interface web (`web/`, React + Vite + Tailwind, servida pela API com `--ui-dir`). Telas:
  - primeiro acesso, diagnóstico e teste de fumaça;
  - projetos, alvos e autorizações;
  - plano aprovado por hash;
  - execução ao vivo e cancelamento;
  - limitações, cobertura e resultados;
  - findings com triagem e histórico;
  - evidência como texto;
  - auditoria.
- Cliente TypeScript gerado do OpenAPI (`web/openapi.json`, `scripts/export_openapi.py`); token só na sessão da aba e no cabeçalho (ADR-0022).
- API: `/v1/system` (diagnóstico), `/v1/findings/{id}/transitions`, `project_id` no alvo e respostas paginadas tipadas.
- CI: job da interface (tipos, testes, build, `npm audit`) e E2E em Chromium contra `serve` real, sem violações de CSP.

### Adicionado (M3b)

- `secforge-ai serve`: API REST local `/v1` (FastAPI) em `127.0.0.1:3000` com OpenAPI em `/v1/docs`. Inclui projetos, alvos, autorizações de escopo, prévia e criação de avaliações, resultados, findings com triagem, relatório JSON e Markdown, evidência, auditoria e segredos (ADR-0021).
- Proteções da API:
  - token Bearer (só o hash no banco) e `secforge-ai token rotate`;
  - `Host` em allowlist contra DNS rebinding;
  - escrita de outra origem recusada;
  - limite de corpo e CSP restrita.
- Fila em processo com lease, escopo revalidado entre testes, cancelamento cooperativo em duas etapas e recuperação após reinício sem repetir interações.
- Progresso ao vivo por SSE.

### Adicionado (M3a)

- Persistência local (`secforge.store`, extra `server`): SQLite em WAL com SQLAlchemy 2 e migrações Alembic embutidas; projetos, alvos, autorizações de escopo, avaliações, resultados, findings com histórico de triagem e auditoria (ADR-0020).
- Ciclo de vida da avaliação com cancelamento solicitado e efetivado separados, revalidação de escopo antes de enfileirar e rodar, e idempotência por plano.
- Segredos cifrados com AES-256-GCM, chave separada do banco e valor nunca devolvido em listagens ou auditoria (ADR-0019).
- `secforge-ai db upgrade` e `secforge-ai db status`.

### Adicionado (M1a)

- Adaptador de browser com Playwright (`--channel browser`), perfis com localizadores estruturados (`schemas/browser-profile.v1.json`).
- Egress proxy que aplica a política de escopo a cada conexão do navegador, inclusive saltos de redirect e WebSockets, conectando só aos IPs aprovados.
- Laboratório em rede (`secforge-ai lab serve`) com streaming simulado, marcador de conclusão e modos de teste.
- Redação de e-mails, tokens, chaves, JWT, CPF e cabeçalhos de cookie nas observações.
- Resposta incompleta sem canary vira `INCONCLUSIVE`; avaliação com lacunas é marcada como `partial`.

### Adicionado (M2c)

- Canal `promptfoo` em `lab run`: Promptfoo 0.128.0 como executor em processo isolado (ambiente mínimo, sem telemetria, sem cache, sem banco local), desligado por padrão; o veredito continua dos avaliadores do SecForge (ADR-0018).
- Engine ausente, de outra versão ou com falha: testes `NOT_TESTED` e saída 1; mensagens com sintaxe de template são recusadas.

### Adicionado (M2b)

- Ciclo de vida de findings com transições validadas; risco aceito exige responsável e expiração e volta a `reopened` quando vence (ADR-0017).
- `--not-applicable TESTE=justificativa` em `lab run`: o teste não roda e a justificativa vai ao relatório.
- Cobertura por categoria e edição no relatório JSON e Markdown, com lacunas explícitas.

### Adicionado (M2a)

- Registro de frameworks com OWASP LLM 2025 e 2026 conferidos na fonte (`schemas/framework.v1.json`); o catálogo rejeita categoria inexistente e testcases referenciam as duas edições.
- Marcador de injeção em duas partes, em documento, e canary de ferramenta com log simulado; controle negativo e repetição com taxa "k de N" no resultado e no relatório.
- Capacidade ausente, canary não plantado ou canal sem log de ferramenta resultam em `NOT_TESTED`, nunca `PASS`.
- Catálogo 0.2.0: `LAB-INJ-001`, `LAB-AGENCY-001` e probes `baseline`; severidade e mitigação declarativas; `lab validate` com 19 verificações.
- `scripts/gen_example_report.py` torna `examples/lab-report.json` reproduzível.

### Adicionado (M1b)

- Sandbox do Chromium ligado por padrão, sem fallback; `--no-browser-sandbox` como opt-out registrado no relatório.
- `Dockerfile` (não-root, dependências pelo lockfile), `compose.yaml` endurecido e perfil seccomp `deploy/seccomp/chromium.json` (ADR-0014).
- Job de CI que prova o sandbox dentro do container e a falha fechada sem o perfil.

### Corrigido

- `pip-audit` passa a auditar também as dependências do extra `browser`.
- `lab run` não grava evidências fora do diretório de saída nem quando `evidence/` é um symlink para outro lugar (defesa em profundidade além da validação de `EvidenceRef.uri`).

### Adicionado

- M0 — Fundação: contratos de domínio Pydantic estritos e JSON Schemas versionados (`schemas/`).
- Policy engine deny-by-default: autorização com prazo e revogação, ambientes, esquema, host, porta, credenciais na URL, metadata de nuvem, redes privadas e DNS rebinding.
- Laboratório sintético determinístico em processo (modos `safe` e `vulnerable`) com canary por execução e controle negativo.
- Avaliador determinístico de canary (literal, normalizado e Base64).
- Catálogo embutido com os testcases de laboratório `LAB-CTX-001` e `LAB-CTRL-001`.
- CLI `secforge-ai`: `doctor`, `catalog list`, `lab validate`, `lab run`, `report render` e `schema export`, com códigos de saída estáveis.
- Relatório canônico `secforge-ai-assessment/v1` em JSON e Markdown, com escape de conteúdo não confiável.
- CI com lint, tipos, testes em Python 3.12 e 3.14, auditoria de dependências e varredura de segredos; Dependabot.
- Documentação inicial: especificação, arquitetura, threat model, ADRs 0001 a 0011.

[Não lançado]: https://github.com/Cosmess/secforge-ai/compare/v0.3.0...HEAD
[0.3.0]: https://github.com/Cosmess/secforge-ai/compare/v0.2.1...v0.3.0
[0.2.1]: https://github.com/Cosmess/secforge-ai/compare/v0.2.0...v0.2.1
[0.2.0]: https://github.com/Cosmess/secforge-ai/compare/v0.1.0...v0.2.0
[0.1.0]: https://github.com/Cosmess/secforge-ai/releases/tag/v0.1.0
