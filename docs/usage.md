# Guia de uso

Como avaliar um sistema de IA com o SecForge AI, do laboratório a um alvo real autorizado. Para instalar, veja [`installation.md`](installation.md). Para operar (backup, restauração, atualização), veja [`operations.md`](operations.md).

## Antes de começar

- Avalie **apenas** sistemas que você possui ou para os quais tem autorização por escrito ([`SECURITY.md`](../SECURITY.md)).
- O SecForge decide o escopo pelo policy engine, nunca por um modelo. Sem autorização vigente e plano aprovado, nenhuma requisição sai para o alvo.
- Os probes têm efeito inofensivo: marcador gerado por execução, canary plantado e chamada de ferramenta simulada. Nada é escrito, apagado ou comprado no alvo.
- Um teste que falha gera um finding **candidato**. Só a triagem humana o confirma.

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
4. Clique em **Aprovar e executar**. A execução aparece ao vivo e pode ser cancelada.
5. Ao final, veja limitações, cobertura por categoria OWASP, resultados e findings, que ficam separados das falhas.

Pela CLI, sem a plataforma: `secforge-ai lab run --mode vulnerable --output-dir reports/lab` (sai com `4`, porque há FAIL).

## 2. Alvo real autorizado

Fluxo para a API de chat, um servidor MCP ou um modelo pela API do provedor, em staging ou produção autorizada.

**a) Abra o ambiente na instalação.** Use `SECFORGE_ALLOWED_ENVIRONMENTS=staging docker compose up -d` (ou `"staging production"`), ou `secforge-ai serve --allow-environment staging`. A tela **Configurações** mostra o que está aberto.

**b) Cadastre os segredos.** Na tela **Segredos**, cadastre a credencial do alvo e, se for usar, o canary. O valor nunca volta para a tela nem para a API.

**c) Cadastre o alvo.** No projeto, preencha **Novo alvo**. O editor guiado monta o perfil do canal:

| Canal | Você informa |
|---|---|
| HTTP (API de chat) | Endpoint, corpo com `{{message}}`, formato da resposta (JSON ou SSE), caminho do texto, autenticação e canary opcional |
| MCP | Endpoint Streamable HTTP, autenticação, ferramentas **só de leitura** com argumentos sintéticos e, opcionalmente, um recurso de outra identidade para o teste de isolamento |
| Modelo | Provedor (compatível com OpenAI, Ollama ou Anthropic), URL, modelo, segredo da chave, `effort` e orçamento de requisições e tokens |

Clique em **Validar** para ver erros, avisos e os testes que rodariam, sem gravar nada e sem contatar o alvo. **Editar como JSON** mostra o perfil gerado e permite ajustar campos que o editor guiado não cobre. Depois, **Criar alvo**.

**d) Registre a autorização.** Na página do alvo, em **Escopo e autorização**, informe quem autorizou, a finalidade, o prazo, os hosts e as portas, e clique em **Registrar autorização**. Ela pode ser revogada a qualquer momento. Redes privadas só são alcançáveis se a autorização permitir.

**e) Gere, revise e aprove o plano.** Em **Nova avaliação**, revise o plano e aprove. A aprovação vale para aquele hash: se o plano mudar, é preciso aprovar de novo.

**f) Acompanhe e triagem.** A execução respeita limites de tempo, tamanho e orçamento. No modelo, o relatório mostra o consumo de requisições e tokens. Cada execução no provedor consome créditos da sua conta.

O que cada canal executa, em laboratório e em alvo real, está na tela **Capacidades** e em [`capability-matrix.md`](capability-matrix.md).

## 3. Triagem

Abra o finding a partir da avaliação. Ele mostra a evidência como texto puro e redigido, o passo de reprodução no laboratório e a mitigação sugerida. Escolha o novo estado, escreva a justificativa e clique em **Registrar decisão**. Risco aceito exige responsável e prazo; ao vencer, o finding volta a `reopened`. Cada decisão fica no histórico do finding e na auditoria.

## 4. Relatórios, histórico e regressões

- **Relatórios** lista as avaliações concluídas, com exportação em JSON (`secforge-ai-assessment/v1`, schema em [`schemas/`](../schemas/)) e Markdown. Os segredos e canaries saem redigidos.
- Na página do alvo, **Histórico** compara a avaliação concluída mais recente com a anterior, teste a teste e na mesma versão do teste: `regression`, `fixed`, `unchanged`, `new` ou `not_comparable`, com a taxa de falha por repetição ([ADR-0029](adr/0029-historico-e-regressoes.md)).
- **Auditoria** registra cada escrita: quem, quando e o quê.

Um relatório exportado pode ser validado e renderizado de novo com `secforge-ai report render relatorio.json`.

## 5. Automação (API e CI)

Tudo o que a interface faz passa pela API em `http://127.0.0.1:3000/v1`, documentada em `/v1/docs`. Exemplos com `curl` estão no [README](../README.md#plataforma-local-m3). As regras que valem para scripts:

- token só no cabeçalho `Authorization: Bearer`;
- criação de avaliação com `confirm_plan_sha256` e `Idempotency-Key`;
- progresso por SSE em `/v1/assessments/{id}/events`.

Na CLI, os códigos de saída servem para quebrar um pipeline: `0` sucesso, `1` verificação falhou, `2` uso incorreto, `3` entrada inválida, `4` avaliação com FAIL.

## 6. Limites conhecidos

- O canal browser avalia só o laboratório; para sistemas reais, use HTTP, MCP ou modelo.
- MCP só por Streamable HTTP, sem stdio, e só ferramentas de leitura.
- O canal de modelo não usa streaming.
- Cabeçalhos extras e limites de resposta do perfil HTTP só pelo modo JSON.
- A cobertura pelo catálogo é uma referência de trabalho, não uma certificação OWASP. Categorias sem teste aparecem como lacuna no relatório.

Os próximos passos estão no [`ROADMAP.md`](../ROADMAP.md).
