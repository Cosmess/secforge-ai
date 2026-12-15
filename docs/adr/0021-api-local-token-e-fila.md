# ADR-0021: API local, token inicial e fila em processo

- **Estado:** Aceito
- **Data:** 2026-12-15
- **Relaciona:** ADR-0002 (UI servida pela API), ADR-0004 (fila em processo), ADR-0020 (persistência), SPEC §11.2 e §14

## Contexto

A plataforma local precisa de uma API para a UI e para automação, com avaliações executadas em segundo plano. Ela roda na máquina do operador, e o maior risco é outro conteúdo da mesma máquina falar com ela: uma página aberta no navegador, por DNS rebinding ou por requisição cross-site. Há um único operador (SPEC §15).

## Decisão

1. **FastAPI sob `/v1`, escutando em `127.0.0.1:3000` por padrão.** Outro endereço gera aviso; no Docker, a porta é publicada só em `127.0.0.1`.
2. **Token Bearer.**
   - Gerado com 256 bits na primeira subida, mostrado uma vez no terminal; só o SHA-256 fica no banco.
   - Comparação em tempo constante.
   - `secforge-ai token rotate` revoga os anteriores e emite outro.
   - Token na query string é recusado (400).
   - Sem cookie, o que elimina CSRF clássico.
   - Só `/v1/health` é público.
3. **Cabeçalho `Host` em allowlist** (`127.0.0.1`, `localhost`, `[::1]` e o que o operador adicionar), com 421 para o resto: bloqueia DNS rebinding. Escrita com `Origin` de outro host é recusada (403).
4. **Corpo limitado a 1 MiB**, e escrita sem `Content-Length` é recusada. **Cabeçalhos:** CSP restrita, `nosniff`, `no-referrer`, `frame-ancestors 'none'` e `Cache-Control: no-store` em `/v1`.
5. **Validação estrita:** campo desconhecido é 422. Erros do repositório viram 404, 403 (escopo) ou 409 (conflito, ciclo de vida, triagem). Falha interna da execução vira `failed` com mensagem genérica, e o detalhe vai só para o log.
6. **Plano aprovado por hash.** `POST /v1/assessments/plan` mostra o que roda e o que não roda, com motivo, além das limitações. `POST /v1/assessments` exige o `plan_sha256` dessa prévia e `Idempotency-Key`: plano alterado é 409, e a mesma chave com o mesmo plano devolve a mesma avaliação.
7. **Fila em processo.** Um executor e uma avaliação por vez.
   - **Execução:** numa thread própria (Promptfoo e laboratório em processo são síncronos), sem travar a API.
   - **Lease:** renovado a cada teste.
   - **Escopo:** revalidado antes de rodar e entre testes. Autorização revogada no meio cancela a execução.
   - **Reinício:** o que estava em `running` vira `failed` e `cancelling` vira `cancelled`. Nada é repetido contra o alvo.
8. **Cancelamento cooperativo em duas etapas.** O pedido grava `cancelling`; o executor para entre dois testes e grava `cancelled`. Resultados parciais de uma execução cancelada não são gravados como relatório.
9. **Progresso por SSE** (`/v1/assessments/{id}/events`). O histórico recente fica em memória, depois vem o estado atual (lido após assinar, para nunca ser mais antigo que o histórico) e, por fim, os eventos ao vivo. O cliente usa `fetch` com stream para mandar o token no cabeçalho, já que `EventSource` não envia cabeçalhos.
10. **Evidência** servida como `text/plain` com `Content-Security-Policy: sandbox` e o hash em `X-Evidence-SHA256`. Nunca é renderizada como HTML.

## Alternativas consideradas

- **Sessão por cookie:** exigiria proteção CSRF e `SameSite`; o token no cabeçalho é mais simples para a UI e para automação.
- **Token na URL do SSE:** vaza em logs e no histórico do navegador.
- **Celery ou worker separado:** contraria o ADR-0004.
- **Cancelamento por `asyncio.Task.cancel`:** não interrompe código síncrono em thread nem garante o estado do alvo; o cancelamento entre testes é verificável.

## Consequências

- **Latência do cancelamento:** igual à duração de um teste em andamento, o que fica documentado.
- **Sem rate limit:** o token de 256 bits torna a força bruta inviável, e a API só escuta localmente. Fica pendente se a API for exposta (modo endurecido).
- **Histórico do SSE:** some no reinício; o estado no banco continua sendo a fonte de verdade.
- **Dependência transitiva:** o FastAPI 0.168 traz `opentelemetry-api` (só a API, sem SDK nem exportador; nada sai do processo).
