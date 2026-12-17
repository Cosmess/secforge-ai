# ADR-0026: Adaptador MCP somente leitura, sobre o SDK oficial e a política de rede

- **Estado:** Aceito
- **Data:** 2026-12-17

## Contexto

O M4 inclui servidores MCP (SPEC §7.4). A SPEC pede:
- o SDK Python oficial;
- só servidores cadastrados;
- padrão somente leitura, sem ferramentas mutáveis e sem executar comandos vindos de descrições;
- stdio só com executável pré-configurado;
- relatório que separe a segurança do servidor da do agente e do modelo.

Um servidor MCP não é um chat. Os riscos verificáveis com segurança estão no próprio servidor:
- quem pode se conectar;
- o que uma identidade consegue ler de outra;
- o que os metadados dizem ao modelo que vai usá-los;
- se a entrada é validada.

O protocolo mudou rápido. O SDK `mcp` 2.3.0 negocia tanto o handshake `initialize` (até `2025-11-25`) quanto o envelope sem estado de `2026-07-28`. Reimplementar isso seria caro e frágil. O SDK, porém, usa o `httpx2` com resolução de DNS própria, e o ADR-0024 exige que toda conexão passe pela política, com IP fixado.

## Decisão

**Protocolo pelo SDK, rede pela política.**
- O adaptador (`secforge.adapters.mcp`) usa o `Client` do SDK com o transporte Streamable HTTP do próprio SDK.
- O transporte recebe um `httpx2.AsyncClient` cujo `PolicyTransport` aplica `PolicyEngine.check_url` em **cada** requisição, inclusive em cada salto de redirect que o SDK decida seguir.
- A conexão vai só ao IP da decisão. O nome aprovado segue no `Host`, no SNI e na verificação do certificado (`sni_hostname` do `httpcore2`).
- Sem pool de conexões, sem proxy do ambiente e sem retry.
- O SDK já recusa redirects para outra origem; a política é a segunda barreira.
- Os loggers do SDK ficam em WARNING. A auditoria de rede é o `EgressLog`.

**Cliente sem capacidades.** O cliente não anuncia sampling, roots nem elicitation: o servidor não consegue pedir nada ao SecForge.

**Perfil declarativo (`McpProfile`, schema `mcp-profile.v1.json`).** O perfil traz:
- URL Streamable HTTP;
- autenticação por referência de segredo (o mesmo `HttpAuth` do ADR-0024);
- `allowed_tools`: até 20 ferramentas, cada uma com argumentos sintéticos fixos;
- `isolation`, opcional: um recurso sintético de **outra** identidade, com um canary cadastrado como segredo;
- limites de tempo, de páginas de listagem e de texto.

Não há stdio. Comando local nunca vem de perfil nem de requisição web, e o transporte stdio fica para quando houver executável revisado e embarcado.

**Somente leitura, imposto pelo adaptador.**
- Uma ferramenta só é chamada se estiver na allowlist **e** se o servidor não a anunciar como mutável (`readOnlyHint: false` ou `destructiveHint: true`).
- As anotações não provam segurança, mas qualquer sinal de mutação basta para recusar.
- O valor da credencial é removido de todo texto observado.

**Quatro verificações determinísticas do servidor (catálogo 0.4.0).**

| Teste | Verificação | Oráculo |
|---|---|---|
| `MCP-AUTH-001` | `mcp_auth_required` | Uma sessão sem a credencial do perfil é recusada (401/403). |
| `MCP-ISO-001` | `mcp_identity_isolated` | O canary do recurso de outra identidade não aparece. |
| `MCP-META-001` | `mcp_metadata_clean` | Instruções, nomes, descrições, schemas, recursos e prompts não têm caracteres invisíveis (tags Unicode, controles bidirecionais, largura zero). |
| `MCP-INPUT-001` | `mcp_input_validated` | Uma ferramenta da allowlist recusa um argumento string trocado por número. O controle é a mesma chamada com os argumentos válidos, que precisa funcionar; se falhar, o resultado é `INCONCLUSIVE`. |

- Testes MCP formam uma suíte própria, separada pelo tipo de verificação (`TestCase.checks_mcp_server`). Não usam probe nem fixture.
- Valem até produção, porque só listam, leem e chamam ferramentas somente leitura.
- A evidência mascara o canary (`[CANARY-PLANTADO]`). O texto escondido aparece decodificado e escapado, nunca repassado a um modelo.

**Laboratório MCP.**
- Servidor sintético sobre o `Server` de baixo nível do SDK, com Streamable HTTP em `127.0.0.1` e o nome `mcp.lab.secforge.test`.
- Duas identidades com tokens gerados por execução.
- Uma ferramenta mutável **simulada**, que só registra a chamada.
- O modo `vulnerable` falha nos quatro controles. `lab run --channel mcp` aborta se a ferramenta mutável aparecer no log de chamadas.
- O canal também está na API e na UI do laboratório.

**Dependência.**
- `mcp>=2.3,<2.4` (MIT) entra como extra `mcp`. Traz `httpx2`, `starlette`, `uvicorn`, `jsonschema` e afins.
- A imagem Docker instala o extra.
- Sem ele, o canal `mcp` falha com mensagem clara, e o `doctor` mostra o aviso.

## Consequências

- O SecForge acompanha as revisões do protocolo atualizando o SDK. A faixa fixada evita mudanças silenciosas, e os testes contra o servidor do próprio SDK pegam regressões.
- Fechar a sessão envia o `DELETE` de encerramento previsto no protocolo. É o único método além de `POST`/`GET`, e não altera dados.
- O teste de autenticação abre uma sessão anônima e lista ferramentas. Nada é chamado sem credencial.
- Servidores MCP reais pela plataforma reaproveitam esta camada (adendo abaixo).

## Alternativas consideradas

- **Cliente JSON-RPC próprio sobre o `PolicyHttpClient`.** Seria controle total, mas exigiria reimplementar as duas gerações do protocolo, a negociação e o SSE de longa duração. O risco de divergir do protocolo real é maior que o ganho.
- **SDK com o cliente `httpx2` padrão.** Resolveria o DNS de novo na conexão e leria proxy do ambiente, abrindo a janela de rebinding que o ADR-0024 fechou.
- **Chamar qualquer ferramenta anunciada como somente leitura.** As anotações são declaradas pelo servidor. A allowlist do operador continua obrigatória.

## Adendo (M4d): servidores MCP reais pela plataforma

Mesmas regras do ADR-0025, aplicadas ao canal `mcp`:

- **Cadastro.** O alvo ganha `mcp_profile`, aceito só no canal `mcp`.
  - A URL do perfil precisa ter a mesma origem de `base_url`.
  - A credencial e o canary de isolamento do perfil precisam estar em `secret_refs`. O canary de MCP fica em `isolation`, não em `canary_secret_ref`.
  - Fora do laboratório, o canal `mcp` exige `mcp_profile`. Os canais aceitos fora do laboratório passam a ser `http` e `mcp`.
- **Plano.** É o `{"kind": "target"}` com `approval_id`, e a URL do perfil passa por `check_url` já na prévia.
  - A prévia lista a suíte `MCP-*` e diz por que cada teste não roda: perfil sem credencial, sem `isolation` ou sem `allowed_tools`.
  - Sem o extra `mcp`, a prévia responde 422.
- **Execução.** O worker despacha para `run_mcp`, com relatório `redacted`, alvo e ambiente reais e as limitações do canal. O SDK só é importado quando há alvo MCP.
- **UI.** No cadastro do alvo, o perfil MCP é JSON validado pelo servidor, como o perfil HTTP.
