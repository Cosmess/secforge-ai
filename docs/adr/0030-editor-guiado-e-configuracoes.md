# ADR-0030: Editor guiado de perfis, validação sem gravar e configurações só leitura

- **Estado:** Aceito
- **Data:** 2026-12-17

## Contexto

O critério de aceite do M5 diz: "operador configura um novo chat sem editar código". Até o M5a, os perfis HTTP, MCP e de modelo eram colados como JSON. O operador só descobria um erro ao criar o alvo, e só o primeiro erro. O ROADMAP também pede uma tela de configurações. As configurações que existem são as opções do `serve`: ambientes avaliáveis, diretório de dados, hosts aceitos, sandbox do Chromium, Promptfoo e interface.

## Decisão

**Editor guiado gera o mesmo JSON declarativo.**
- `web/src/lib/profiles.ts` monta o perfil a partir de um formulário por canal:
  - HTTP: endpoint, corpo com `{{message}}`, formato JSON ou SSE, caminhos da resposta, autenticação e canary;
  - MCP: endpoint, autenticação, ferramentas permitidas com argumentos e isolamento;
  - modelo: provedor, URL, modelo, chave, prompt de sistema, canary, `effort` (só Anthropic) e orçamento.
- O modo avançado mostra o JSON gerado e permite editá-lo. As duas formas chegam ao servidor como o mesmo perfil, validado pelo mesmo schema.
- `secret_refs` é derivado do perfil (credencial, canary, chave), não digitado.
- O navegador nunca recebe valores de segredo, só os nomes (`GET /v1/secrets`).
- Nada no perfil é executado. O corpo da requisição é JSON com marcadores.

**Validação sem gravar: `POST /v1/targets/validate`.**
- Aplica as mesmas regras do cadastro (`_check_target`), compartilhadas com `POST /v1/targets`, e verifica se o projeto existe e se o alvo é novo.
- Devolve todos os erros de schema, não só o primeiro.
- Fora do laboratório, mostra que testes rodariam e por quê (as mesmas prévias do plano: `_http_preview`, `_model_preview`, `_mcp_preview`).
- Avisa quando o ambiente não está habilitado na instalação e lembra que cada avaliação exige autorização de escopo.
- Não grava, não audita e não contata o alvo. Não resolve DNS nem checa escopo, porque ainda não há autorização.

**Configurações só leitura: `GET /v1/settings`.**
- Lista o que o `serve` recebeu, com a opção e a variável de ambiente que mudam cada valor.
- Não há escrita: `PUT` dá 405.

## Alternativas consideradas

- **Configurações editáveis pela interface.** Recusada. Quem tem o token da API poderia:
  - habilitar `production`;
  - aceitar outros hosts no cabeçalho `Host`;
  - desligar o sandbox do Chromium.
  
  Isso amplia a superfície de ataque sem acesso à máquina. Essas decisões ficam com quem inicia o processo (deny-by-default, ADR-0025).
- **Gerar o formulário a partir do JSON Schema.** Adiada. Um formulário genérico não explica `{{message}}`, caminhos de resposta ou o efeito do canary. Os perfis têm poucos campos relevantes.
- **Validar só no cliente.** Recusada como fonte de verdade. O servidor continua validando tudo; o cliente só checa JSON, inteiros e `{{message}}` para dar retorno imediato.

## Consequências

- Campos novos num perfil exigem mudança no formulário. O modo JSON cobre o que o formulário não tem, como cabeçalhos extras ou limites de resposta.
- Mudanças no JSON avançado não voltam ao formulário. Voltar ao formulário descarta a edição do JSON.
- Os testes cobrem o formulário gerando perfis válidos (`web/src/test/profiles.test.ts`), a validação na API e o fluxo no navegador (E2E).
