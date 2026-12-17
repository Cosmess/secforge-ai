# ADR-0028: Matriz de capacidades derivada do código

- **Estado:** Aceito
- **Data:** 2026-12-17

## Contexto

O critério de aceite do M4 (SPEC §15) exige uma "matriz de capacidades correta". A SPEC §8.1 traz uma matriz de cobertura **planejada** por tipo de acesso, qualitativa ("observável", "parcial", "limitado"). Ela não diz o que a plataforma executa hoje.

Depois do M4 há quatro canais (browser, HTTP, MCP e modelo), cada um em laboratório e, em parte, em alvos reais. As regras sobre o que roda estavam espalhadas:
- capacidades declaradas por cada adaptador;
- capacidades extras do laboratório (canary e ferramenta simulada);
- suítes escolhidas pelo runner do laboratório e pelo de alvos;
- pré-condições das prévias de plano da API (canary cadastrado, SSE, `plant_canary`, `auth`, `isolation`, `allowed_tools`).

Uma matriz escrita à mão divergiria desse código na primeira mudança.

## Decisão

**Uma fonte única: `secforge.assessment.capabilities`.**

**Rotas de acesso.** Cada rota é um canal num tipo de acesso (laboratório ou alvo real). Ela declara:
- as capacidades sempre presentes;
- as condicionais, com a condição em texto;
- a suíte (`lab`, `target` ou `mcp`);
- os canais do `lab run` que a usam;
- uma nota.

O browser em alvo real aparece como rota **não suportada**.

**As regras são as do código.**
- As suítes (`lab_chat_suite`, `target_suite`, `mcp_suite`) passam a morar no módulo. `lab_suite`, `target_tests` e `mcp_tests` delegam para elas.
- As capacidades efetivas de alvos reais (`http_target_capabilities`, `model_target_capabilities`) e as pré-condições MCP (`MCP_CONDITIONS`, `mcp_condition`) vêm do mesmo módulo e são usadas pelas prévias da API.
- O plano mostrado ao operador e a matriz usam, portanto, a mesma regra.

**A matriz é calculada:**
- por teste, para cada rota, a célula é uma de:
  - `runs`;
  - `conditional`, com as condições;
  - `missing_capability`, com as capacidades ausentes;
  - `not_in_suite`;
  - `unsupported`.
- por categoria OWASP de cada edição, para cada rota, o nível é:
  - `verified`, se algum teste roda;
  - `conditional`;
  - `none`.

**Conferida por teste, não por revisão.**
- Cada canal do `lab run` pertence a exatamente uma rota, e a suíte da rota é a do runner.
- As capacidades do laboratório são comparadas com as dos adaptadores (HTTP JSON e SSE, browser, modelo) e do runner (em processo, Promptfoo).
- As regras de alvo real são comparadas com as funções usadas na prévia, para todas as combinações de condição.
- Para cada canal de laboratório sem dependência externa, o `lab run` real confirma a matriz:
  - célula `runs` vira resultado executado;
  - `missing_capability` vira `NOT_TESTED`;
  - o conjunto de testes é o da suíte.
- `docs/capability-matrix.md` é gerado (`secforge-ai catalog matrix`), e um teste exige que esteja em dia.

**Onde aparece:**
- `secforge-ai catalog matrix [--format markdown|json]`;
- `GET /v1/catalogs/capability-matrix`;
- tela **Capacidades** da UI;
- `docs/capability-matrix.md`.

## Consequências

- A matriz mostra o que a plataforma faz, não o que planeja. A tabela qualitativa da SPEC §8.1 continua sendo o escopo planejado.
- Um novo canal, teste ou pré-condição sem rota ou regra correspondente quebra os testes até a matriz ser atualizada.
- "Roda" significa que o teste é executado, não que a categoria está coberta. A documentação repete a ressalva da SPEC: ausência de evidência não é ausência de vulnerabilidade.
- A matriz não entra no relatório de cada avaliação. O relatório já traz a cobertura por categoria e o motivo de cada `NOT_TESTED`.
