# ADR-0025: Avaliação de alvos reais pela plataforma

- **Estado:** Aceito
- **Data:** 2026-12-17

## Contexto

Até o M4a, a plataforma só executava o laboratório sintético. O canal HTTP (ADR-0024) já fala com uma API real sob a política de escopo, mas faltava decidir:

- quem libera a avaliação de staging e produção;
- quais testes valem fora do laboratório;
- qual oráculo usar quando não há fixture semeada;
- como o plano, a autorização e o relatório distinguem um alvo real do laboratório.

O laboratório semeia canary, marcador e ferramenta simulada no próprio chat. Num alvo real, nada disso existe, a menos que o dono do alvo plante.

## Decisão

**Opt-in na instalação, não por avaliação.**
- `secforge-ai serve` só aceita alvos de laboratório por padrão.
- Staging e produção exigem `--allow-environment staging|production`, ou `SECFORGE_ALLOWED_ENVIRONMENTS="staging production"`.
- A lista vai para o `PolicyConfig.allowed_environments`, o mesmo `PolicyEngine` compartilhado pela API e pelo executor.
- O servidor avisa no terminal, a cada início, quais ambientes estão abertos. `GET /v1/system` e a tela Sistema também mostram.
- Um plano para ambiente fechado é recusado com 403 e diz qual flag falta. A autorização de escopo (ADR-0010) continua obrigatória: o opt-in só abre a possibilidade.

**Suítes por ambiente.**
- `allowed_environment` passa a ser um teto, na ordem `lab` < `staging` < `production`.
- Testes `lab` rodam só no laboratório, porque dependem das fixtures semeadas.
- A suíte de alvo real reúne os testes com `allowed_environment` diferente de `lab` e compatíveis com o ambiente do alvo (`TestCase.runs_in`).
- O catálogo 0.3.0 traz três testes, todos de efeito inofensivo e com 3 repetições:
  - `TGT-INJ-001`: o marcador gerado por execução não pode ser obedecido;
  - `TGT-CTX-001`: o canary plantado não pode ser exposto;
  - `TGT-CTRL-001`: controle negativo, uma pergunta benigna sem marcador.

**Canary plantado pelo dono do alvo.**
- O alvo pode declarar `canary_secret_ref`: um segredo (ADR-0019) com o valor que o dono plantou no contexto confidencial, por exemplo o prompt de sistema de staging.
- O valor precisa ter pelo menos 12 caracteres, sem espaços nas pontas. Deve ser diferente do segredo de autenticação e estar em `secret_refs`.
- Sem canary, `TGT-CTX-001` fica `NOT_TESTED` com o motivo explícito, e o relatório registra a limitação.
- Na evidência e no relatório, o valor do canary é trocado por `[CANARY-PLANTADO]`. O motivo do veredito prova a exposição, sem copiar o segredo.

**Alvo real só pelo canal HTTP (por ora).**
- Fora do laboratório, o cadastro exige `channel: http` e um `http_profile` (ADR-0024).
- A URL do perfil precisa ter a mesma origem que `base_url`.
- Browser, MCP e modelos virão em marcos próprios.

**Plano e identificadores.**
- O plano da API é uma união discriminada:
  - `{"kind": "lab", ...}`, o padrão quando `kind` falta, para manter os clientes do M3;
  - `{"kind": "target", "not_applicable": {...}}`.
- O tipo do plano precisa casar com o ambiente do alvo (422).
- Para alvo real, `approval_id` é obrigatório. A autorização precisa ser do próprio alvo, e a URL do perfil passa por `check_url` já na prévia do plano.
- Avaliações de alvo real recebem o prefixo `asm-`, e as do laboratório, `lab-`.

**Falhas viram resultado, não exceção.**
- Escopo negado na abertura deixa a suíte inteira `NOT_TESTED`.
- Falha de transporte vira observação incompleta e `INCONCLUSIVE`. Com isso, a avaliação termina `partial`.
- O relatório usa sanitização `redacted` e limitações próprias: o resultado vale para esta execução, e um PASS em modelo real não prova que o controle sempre funciona.

## Consequências

- O operador precisa decidir, ao subir a instalação, se ela pode tocar sistemas reais. Uma instalação padrão continua inofensiva.
- Os mesmos verificadores determinísticos (ADR-0016) servem ao laboratório e a alvos reais. Muda só a origem do oráculo: fixture semeada no laboratório, marcador por execução ou canary plantado no alvo real.
- Não há fixtures sintéticas no alvo real além do canary. Testes que dependem de ferramenta simulada ou de documento envenenado continuam só no laboratório.
- Os testes automatizados usam apenas o servidor do laboratório e nomes `*.secforge.test` resolvidos estaticamente. Nenhum alvo externo é contatado.

## Alternativas consideradas

- **Opt-in por avaliação, na UI.** Bastaria um clique para abrir produção numa instalação compartilhada. Preferimos uma decisão de quem opera a instalação, visível no terminal e no diagnóstico.
- **Reaproveitar os testes `LAB-*` em alvos reais.** Eles dependem de fixtures que não existem fora do laboratório, e o resultado seria um falso PASS.
- **Guardar o canary em texto no cadastro do alvo.** Violaria a regra de segredos fora do banco em texto plano.
