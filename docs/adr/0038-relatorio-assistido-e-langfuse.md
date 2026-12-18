# ADR-0038: Redação assistida de relatório e Langfuse opcional

- **Estado:** Aceito
- **Data:** 2026-12-18
- **Relaciona:** ADR-0037 (juiz calibrado), ADR-0024 (cliente HTTP com política), SPEC §9.1, §14.2 e M6

## Contexto

O M6 pede duas coisas além do juiz:
- redação de relatório assistida;
- Langfuse opcional, "sem payloads sensíveis por padrão".

O relatório canônico é gerado pelo código e não pode depender de modelo. Um resumo executivo em prosa, porém, poupa tempo de quem precisa explicar o resultado a outras pessoas. O risco é o modelo inventar números ou impactos, ou receber dados do alvo que não deveriam sair.

O Langfuse aceita traces OpenTelemetry em `POST /api/public/otel/v1/traces` (OTLP/HTTP, JSON ou protobuf). A autenticação usa `Authorization: Bearer <chave secreta>`, `langfuse-project-id` e `x-langfuse-ingestion-version: 4`. A API antiga `POST /api/public/ingestion` foi aposentada no Langfuse Cloud em 2026-11-16 (documentação do Langfuse, conferida em 2026-12-18).

## Decisão

1. **Rascunho só com dados estruturados.**
   - O modelo configurado para o juiz recebe, em JSON delimitado:
     - canal, ambiente e estado;
     - contagens de resultados;
     - findings: título, severidade, categoria, estado e testes;
     - testes com falha e suas taxas;
     - lacunas de cobertura e limitações;
     - se existir, a contagem das opiniões do juiz.
   - Não recebe transcrições, evidências, URLs, reprodução nem segredos.
   - O prompt `draft-v1` manda usar só os fatos dados e lembra que falha de teste não é vulnerabilidade confirmada.
2. **Saída estrita e rotulada.**
   - O modelo responde em JSON: `summary` (até 2.000 caracteres), `risks` e `next_steps` (até 6 itens de 300 caracteres), validados e redigidos.
   - O documento `secforge-ai-report-draft/v1` registra modelo, versão do prompt e o sha256 dos dados enviados, e traz as limitações.
   - Ele não entra no relatório canônico nem muda resultados ou findings. A interface o mostra como texto, sob o aviso "Rascunho gerado por IA".
3. **Números conferidos.** Os números do rascunho que não aparecem nos dados enviados vão para `unverified_numbers`, e a interface e a CLI avisam. É uma checagem barata contra invenção, não uma prova de veracidade.
4. **Sem calibração para redigir.** O rascunho não classifica nada e é sempre revisado pelo operador. Exige só que o modelo esteja configurado, e usa o mesmo egress e o mesmo orçamento do juiz.
5. **Rascunho efêmero na plataforma.** A plataforma guarda o último rascunho de cada avaliação só em memória; ele some ao reiniciar. A auditoria registra `report.drafted` com o modelo e a contagem de números não conferidos, sem o texto. Pela CLI, `judge draft` grava o rascunho num arquivo.
6. **Langfuse por OTLP, só com metadados.**
   - Com `langfuse` na configuração do juiz, cada trabalho (calibração, revisão ou rascunho) vira um trace com um span por chamada ao provedor.
   - Os spans são montados a partir de `CallRecord`, que não tem campo de texto. Levam:
     - tipo da chamada, provedor e modelo (`langfuse.observation.model.name` e `gen_ai.request.model`);
     - início, fim e estado;
     - tokens (`gen_ai.usage.input_tokens` e `gen_ai.usage.output_tokens`);
     - validade da saída, rótulo (lista fechada) e ID do teste do catálogo.
   - Nunca saem prompts, transcrições, respostas, justificativas, rascunhos, URLs do alvo ou IDs de avaliação.
   - "Por padrão" vira "sempre": não existe opção para enviar payloads.
7. **Egress e chave.**
   - O envio passa pelo `PolicyHttpClient`, com autorização só para o host do Langfuse. Rede privada exige `allow_private_network: true`, como num Langfuse local.
   - A chave secreta é uma referência de segredo: cofre na plataforma, `SECFORGE_SECRET_<REF>` na CLI.
   - Falha de exportação vira aviso (`trace_warning`) e nunca falha o trabalho.

## Consequências

- O operador ganha um ponto de partida para o resumo executivo sem expor dados do alvo, e acompanha custo e latência do juiz no Langfuse sem que nada sensível saia.
- A checagem de números não pega invenções sem número, como um impacto exagerado. Por isso o rascunho é rotulado e só serve de base para revisão.
- O Langfuse só vê agregados técnicos. Para depurar o que o modelo respondeu, a fonte continua sendo a opinião e o rascunho guardados localmente.
- Os nomes `gen_ai.*` seguem as convenções semânticas do OpenTelemetry para IA generativa. Se o Langfuse calcula custo a partir deles depende da versão do Langfuse, e isso não foi verificado contra uma instância real.

## Alternativas consideradas

- **Rascunho com trechos da evidência:** daria mais contexto, mas mandaria conteúdo do alvo ao provedor sem necessidade, num texto que o operador vai reescrever de qualquer forma. Rejeitado.
- **Inserir o rascunho no relatório canônico:** misturaria texto de modelo com o resultado determinístico. Rejeitado; o rascunho fica ao lado.
- **API de ingestão antiga do Langfuse ou o SDK:** a API antiga foi aposentada, e o SDK enviaria entradas e saídas por padrão, fora do `PolicyHttpClient`. Rejeitados.
- **Opção para enviar payloads ao Langfuse:** a SPEC permite como opt-in, mas os payloads do SecForge contêm conteúdo do alvo. Sem caso de uso que justifique, rejeitado.
