# ADR-0013: Localizadores estruturados nos perfis de browser

- **Estado:** Aceito
- **Data:** 2026-12-15

## Contexto

A proposta original definia seletores como strings CSS. Seletores do Playwright em string aceitam motores encadeados (`>>`) e motores internos, o que torna o perfil, que é dado declarativo e pode vir de terceiros ou do Recorder, uma superfície de execução difícil de auditar. A spec também pede preferência por roles, labels e test IDs.

## Decisão

Cada elemento do perfil é um `Locator` estruturado: `by` em `testid`, `role` (com `name` opcional), `label` ou `css`. O adaptador traduz para `get_by_test_id`, `get_by_role`, `get_by_label` ou `locator("css=...")` com o motor CSS explícito. Seletores CSS não podem conter `>>` nem `javascript:`. Campos desconhecidos são rejeitados (`schemas/browser-profile.v1.json`).

## Alternativas consideradas

- Strings livres do Playwright: flexíveis, mas permitem trocar de motor e encadear.
- XPath: frágil e sem vantagem sobre os localizadores semânticos.

## Consequências

Perfis ficam um pouco mais verbosos, mas são validáveis e previsíveis. O Recorder (M5) gera localizadores neste formato.
