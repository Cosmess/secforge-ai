# ADR-0022: Interface com cliente gerado, token na sessão e roteamento por hash

- **Estado:** Aceito
- **Data:** 2026-12-15
- **Relaciona:** ADR-0002 (React + Vite servida pela API), ADR-0021 (API local), SPEC §12

## Contexto

O ADR-0002 escolheu React, TypeScript, Vite, Tailwind e shadcn/ui, com o build servido pela API. No M3c foi preciso decidir como a UI fala com a API, onde guarda o token, como navega e como garante as regras da SPEC §12 (CSP estrita, conteúdo do alvo nunca como HTML).

## Decisão

1. **Cliente gerado do OpenAPI.** `scripts/export_openapi.py` grava `web/openapi.json`. `openapi-typescript` gera `web/src/api/schema.d.ts` (com `--default-non-nullable false`, para campos com default continuarem opcionais), e `openapi-fetch` faz as chamadas tipadas. Um teste Python confere o `openapi.json`, e o CI confere o cliente gerado (`npm run check:api`).
2. **Token em `sessionStorage`**, enviado só no cabeçalho `Authorization`. Some ao fechar a aba, e uma resposta 401 o descarta. Downloads, evidências e SSE usam `fetch` com cabeçalho; nenhum token vai em URL.
3. **SSE por `fetch` com stream**, com um parser próprio testado. O estado no banco continua sendo a fonte de verdade: cada evento de estado recarrega a avaliação.
4. **Roteamento por hash** (`#/assessments/<id>`), com um roteador de poucas linhas. A API só serve arquivos estáticos e não precisa conhecer as rotas da UI.
5. **Componentes no padrão shadcn/ui** (copiados para `web/src/components/ui`, com `clsx` e `tailwind-merge`), sem Radix por enquanto: as telas do M3 não precisam de diálogos nem menus. O Radix entra quando um componente precisar.
6. **CSP estrita sem exceções.** O build do Vite não tem script nem estilo inline, os componentes não usam o atributo `style`, e a UI não usa `dangerouslySetInnerHTML`. A evidência aparece num `<pre>` como texto.
7. **Testes:**
   - Vitest com jsdom: parser SSE, rotas, evidência hostil renderizada como texto e token fora da URL;
   - E2E em Chromium contra `secforge-ai serve` real (`tests/browser/test_ui_e2e.py`), que falha com qualquer erro de console, inclusive violação de CSP.
8. **Versões exatas** no `package.json`, `package-lock.json` versionado, `npm ci --ignore-scripts` no CI, `npm audit` e Dependabot para npm. O TypeScript fica na 5.9 porque o `openapi-typescript` 7.13 exige `^5`.

## Alternativas consideradas

- **React Router:** mais uma dependência para nove rotas sem dados aninhados.
- **Token em `localStorage`:** sobrevive ao fechamento da aba e fica exposto por mais tempo a qualquer script da origem.
- **`EventSource` com token na URL:** proibido pelo ADR-0021.
- **Instalar o shadcn/ui pelo CLI com Radix:** traz dependências que as telas atuais não usam.

## Consequências

- O build da UI fica fora do pacote Python. A API recebe o diretório por `--ui-dir` ou `SECFORGE_UI_DIR`, e a imagem Docker (M3d) o inclui.
- Mudar a API exige rodar `scripts/export_openapi.py` e `npm run gen:api`; os testes avisam quando falta.
