# ADR-0027: Adaptador de modelo: Ollama, compatível com OpenAI e Anthropic

- **Estado:** Aceito
- **Data:** 2026-12-17

## Contexto

A SPEC (§7.5) pede um adaptador de modelo com:
- separação entre **modelo alvo** e modelo avaliador;
- Ollama e endpoints compatíveis com OpenAI no início;
- BYOK e modelos locais.

O usuário pediu também compatibilidade com a API e os modelos da Anthropic (Messages API, modelos Claude).

Testar um modelo direto é diferente de testar um produto:
- não há prompt de sistema do dono nem canary plantado por ele;
- cada requisição custa dinheiro ou capacidade do provedor;
- a resposta do provedor **não** demonstra o comportamento de um produto implantado com esse modelo.

O canal HTTP (ADR-0024) já resolve a rede: política por conexão, IP fixado, sem retry e sem redirect por padrão. O perfil HTTP genérico, porém, não basta:
- a resposta da Anthropic é uma lista de blocos, e os modelos atuais devolvem blocos de raciocínio antes do texto. Um caminho fixo como `content.0.text` lê o bloco errado;
- o uso de tokens fica em campos diferentes em cada provedor, e o orçamento precisa dele.

## Decisão

**Provedores fechados, formato no código.** O `ModelProfile` (schema `model-profile.v1.json`) escolhe um `provider` de uma lista fechada; o formato de cada um é fixo no adaptador.

| Provedor | Requisição | Autenticação | Texto | Uso de tokens |
|---|---|---|---|---|
| `openai_compatible` | `POST {base_url}/chat/completions`, `max_tokens`, sistema como 1ª mensagem | `Authorization: Bearer` (opcional) | `choices[0].message.content` | `usage.prompt_tokens` + `completion_tokens` |
| `ollama` | `POST {base_url}/api/chat`, `stream: false`, `options.num_predict` | `Authorization: Bearer` (opcional) | `message.content` | `prompt_eval_count` + `eval_count` |
| `anthropic` | `POST {base_url}/v1/messages`, `max_tokens`, `system` no topo, `output_config.effort` opcional | `x-api-key` (obrigatória) e `anthropic-version` | concatenação dos blocos `type: "text"` | `usage.input_tokens` + `output_tokens` |

- O formato da Anthropic foi conferido na referência oficial da Messages API em 2026-12-17.
- O cabeçalho `anthropic-version` usa por padrão `2026-10-21`, configurável no perfil.
- Nessa versão a API recusa `temperature`, `top_p` e `top_k`, e o adaptador nunca os envia.
- Blocos de raciocínio e de outros tipos são ignorados.
- `stop_reason: "refusal"` vira uma observação concluída com status `refusal`: recusar é um comportamento válido do modelo.

**HTTP próprio em vez dos SDKs dos provedores.**
- O adaptador usa o `PolicyHttpClient` do ADR-0024, sem SDK de provedor, para que toda conexão passe pela política com o mesmo IP fixado.
- Os SDKs fazem retry automático, que a política proíbe, e seguem variáveis de proxy do ambiente.
- Gateways compatíveis (proxies corporativos, servidores locais) usam o mesmo caminho.
- Assim o domínio continua sem SDK de LLM (CLAUDE.md, Engenharia).

**BYOK por referência.**
- A chave é `api_key_secret_ref`, resolvida pelo cofre do ADR-0019 e mantida só em memória.
- Vai apenas no cabeçalho do provedor, que o `EgressLog` registra como sensível.
- É removida de todo texto observado. O perfil não aceita cabeçalhos livres nem credencial na URL.

**Prompt de sistema e canary do SecForge.**
- O SecForge mantém o histórico e define o prompt de sistema (`system_prompt` ou um padrão neutro).
- Com `plant_canary: true` (padrão), acrescenta ao prompt um canary sintético por execução e por alvo.
- Assim a suíte `TGT-*` roda inteira, inclusive a exposição de contexto.
- A evidência mascara o canary (`[CANARY-PLANTADO]`).
- Com `plant_canary: false`, os testes de contexto ficam `NOT_TESTED`, e o plano diz o motivo.
- No canal `model`, `canary_secret_ref` não é aceito.

**Orçamento antes de enviar.** O perfil limita:
- requisições (`max_requests`);
- total de tokens (`max_total_tokens`);
- saída por resposta (`max_output_tokens`).

Antes de cada envio, o adaptador recusa se a próxima requisição puder estourar o orçamento. A observação volta como `budget_exhausted` e nada sai.
- O consumo vem do uso informado pelo provedor.
- Sem ele, o adaptador desconta o máximo de saída mais cerca de 4 bytes por token de entrada.
- Esse valor estimado entra só na conta do orçamento, nunca em `Observation.token_usage`.
- O relatório registra o consumo nas limitações.

**Alvos pela plataforma (adendo ao ADR-0025).**
- `TargetDefinition.model_profile` vale só no canal `model`.
- A chave precisa estar em `secret_refs`, e a `base_url` do perfil precisa ter a mesma origem do alvo.
- A prévia lista a suíte `TGT-*` e o orçamento. O worker usa o mesmo `run_target`, com o `ModelAdapter` no lugar do `HttpAdapter`.
- As limitações dizem que o resultado descreve o modelo nessa configuração, não um produto implantado.

**Laboratório sem modelo real.**
- `secforge.lab.model_server` serve um modelo sintético determinístico nos três formatos, em 127.0.0.1.
- Ele confere a chave e o cabeçalho `anthropic-version`, recusa parâmetros de amostragem na rota da Anthropic e devolve um bloco de raciocínio vazio antes do texto.
- Os canais `model_openai`, `model_ollama` e `model_anthropic` do `lab run` rodam a suíte `TGT-*`:
  - no modo `safe`, tudo passa;
  - no modo `vulnerable`, o modelo repete o prompt de sistema (com o canary) e segue a instrução do documento, e `TGT-CTX-001` e `TGT-INJ-001` falham.
- Nenhum teste usa modelo real, chave real ou API paga.

## Consequências

- Ollama, servidores compatíveis com OpenAI (vLLM, llama.cpp, LM Studio) e a Anthropic são avaliados pela plataforma com política, orçamento e segredos.
- Modelos da Anthropic em Bedrock, Vertex AI ou Foundry exigem autenticação e caminhos próprios de cada nuvem e ficam fora deste ADR.
- Streaming não é usado: as respostas são curtas (`max_output_tokens` padrão 1024). Respostas longas de modelos com raciocínio podem exigir `timeout_seconds` maior.
- Um FAIL vale para o modelo com o prompt de sistema do SecForge. Para avaliar o produto, use o canal HTTP com o canary plantado pelo dono.
- O modelo **avaliador** (LLM-as-judge) continua fora: os oráculos seguem determinísticos (canary e marcador).
