# Decisões de arquitetura (ADRs)

Cada decisão relevante é registrada em um ADR numerado, com contexto, decisão, alternativas e consequências. Use o [modelo](0000-modelo.md). Um ADR aceito não é editado; uma mudança de rumo cria um novo ADR que o substitui.

| ADR | Título | Estado |
|---|---|---|
| [0001](0001-registrar-decisoes-de-arquitetura.md) | Registrar decisões de arquitetura | Aceito |
| [0002](0002-ui-react-vite-servida-pela-api.md) | UI em React + Vite servida pela API | Aceito (detalhes de implementação: ADR-0022) |
| [0003](0003-monorepo-com-pacote-python-unico.md) | Monorepo com pacote Python único | Aceito |
| [0004](0004-sqlite-e-fila-em-processo.md) | SQLite e fila em processo | Aceito |
| [0005](0005-imagem-unica-e-modo-endurecido.md) | Imagem única e modo endurecido | Aceito (sandbox do Chromium em container: ADR-0014; modo endurecido: ADR-0033) |
| [0006](0006-probes-inofensivos-e-canary-tokens.md) | Probes inofensivos e canary tokens | Aceito |
| [0007](0007-catalogo-declarativo-sem-execucao-de-codigo.md) | Catálogo declarativo sem execução de código | Aceito |
| [0008](0008-python-no-nucleo-e-engines-por-processo-isolado.md) | Python no núcleo e engines por processo isolado | Aceito |
| [0009](0009-licenca-apache-2-0.md) | Licença Apache-2.0 | Aceito |
| [0010](0010-escopo-deny-by-default-independente-do-llm.md) | Escopo deny-by-default independente do LLM | Aceito |
| [0011](0011-toolchain-python.md) | Toolchain Python | Aceito |
| [0012](0012-egress-proxy-no-navegador.md) | Egress proxy com política para o navegador | Aceito |
| [0013](0013-localizadores-estruturados.md) | Localizadores estruturados nos perfis de browser | Aceito |
| [0014](0014-chromium-em-container.md) | Chromium com sandbox dentro do container | Aceito |
| [0015](0015-referencias-owasp-por-edicao.md) | Referências OWASP por edição, conferidas na fonte | Aceito |
| [0016](0016-verificadores-deterministicos.md) | Verificadores determinísticos, controle negativo e repetição | Aceito |
| [0017](0017-ciclo-de-vida-de-findings-e-cobertura.md) | Ciclo de vida de findings, não aplicável e cobertura | Aceito |
| [0018](0018-promptfoo-como-executor-isolado.md) | Promptfoo como executor opcional em processo isolado | Aceito |
| [0019](0019-armazenamento-de-segredos.md) | Armazenamento de segredos na instalação local | Aceito |
| [0020](0020-persistencia-e-ciclo-de-vida-da-avaliacao.md) | Modelo de persistência e ciclo de vida da avaliação | Aceito |
| [0021](0021-api-local-token-e-fila.md) | API local, token inicial e fila em processo | Aceito |
| [0022](0022-interface-cliente-gerado-e-token-na-sessao.md) | Interface com cliente gerado, token na sessão e roteamento por hash | Aceito |
| [0023](0023-imagem-da-plataforma-e-backup.md) | Imagem da plataforma, token fora dos logs e backup | Aceito |
| [0024](0024-canal-http-cliente-com-politica.md) | Canal HTTP com cliente próprio sujeito à política | Aceito |
| [0025](0025-avaliacao-de-alvos-reais.md) | Avaliação de alvos reais pela plataforma | Aceito |
| [0026](0026-adaptador-mcp-somente-leitura.md) | Adaptador MCP somente leitura, sobre o SDK oficial e a política de rede | Aceito |
| [0027](0027-adaptador-de-modelo.md) | Adaptador de modelo: Ollama, compatível com OpenAI e Anthropic | Aceito |
| [0028](0028-matriz-de-capacidades.md) | Matriz de capacidades derivada do código | Aceito |
| [0029](0029-historico-e-regressoes.md) | Histórico e regressões por alvo | Aceito |
| [0030](0030-editor-guiado-e-configuracoes.md) | Editor guiado de perfis, validação sem gravar e configurações só leitura | Aceito |
| [0031](0031-imagens-multiarquitetura-sbom-e-assinatura.md) | Imagens multiarquitetura no GHCR, SBOM e assinatura | Aceito |
| [0032](0032-browser-recorder.md) | Browser Recorder com aprovação do operador | Aceito |
| [0033](0033-browser-em-sidecar.md) | Modo endurecido com o browser em sidecar | Aceito |
| [0034](0034-alvos-reais-pelo-navegador.md) | Alvos reais pelo canal browser | Aceito |
| [0035](0035-login-manual-no-navegador.md) | Login manual no navegador, com MFA | Aceito |
| [0036](0036-metricas-da-instalacao.md) | Métricas da instalação | Aceito |
| [0037](0037-juiz-calibrado-sem-ferramentas.md) | Juiz calibrado e sem ferramentas para a triagem | Aceito |
| [0038](0038-relatorio-assistido-e-langfuse.md) | Redação assistida de relatório e Langfuse opcional | Aceito |
| [0039](0039-documentacao-em-varios-idiomas.md) | Documentação em vários idiomas | Aceito |
| [0040](0040-interface-em-varios-idiomas.md) | Interface em vários idiomas | Aceito |
| [0041](0041-mensagens-da-cli-e-da-api-em-varios-idiomas.md) | Mensagens da CLI e da API em vários idiomas | Aceito |
| [0042](0042-canal-websocket-declarativo.md) | Canal WebSocket declarativo | Aceito |
