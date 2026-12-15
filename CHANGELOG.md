# Changelog

Formato baseado em [Keep a Changelog](https://keepachangelog.com/pt-BR/1.1.0/). O projeto ainda não tem releases.

## [Não lançado]

### Adicionado (M1a)

- Adaptador de browser com Playwright (`--channel browser`), perfis com localizadores estruturados (`schemas/browser-profile.v1.json`).
- Egress proxy que aplica a política de escopo a cada conexão do navegador, inclusive saltos de redirect e WebSockets, conectando só aos IPs aprovados.
- Laboratório em rede (`secforge-ai lab serve`) com streaming simulado, marcador de conclusão e modos de teste.
- Redação de e-mails, tokens, chaves, JWT, CPF e cabeçalhos de cookie nas observações.
- Resposta incompleta sem canary vira `INCONCLUSIVE`; avaliação com lacunas é marcada como `partial`.

### Adicionado (M1b)

- Sandbox do Chromium ligado por padrão, sem fallback; `--no-browser-sandbox` como opt-out registrado no relatório.
- `Dockerfile` (não-root, dependências pelo lockfile), `compose.yaml` endurecido e perfil seccomp `deploy/seccomp/chromium.json` (ADR-0014).
- Job de CI que prova o sandbox dentro do container e a falha fechada sem o perfil.

### Corrigido

- `pip-audit` passa a auditar também as dependências do extra `browser`.
- `lab run` não grava evidências fora do diretório de saída nem quando `evidence/` é um symlink para outro lugar (defesa em profundidade além da validação de `EvidenceRef.uri`).

### Adicionado

- M0 — Fundação: contratos de domínio Pydantic estritos e JSON Schemas versionados (`schemas/`).
- Policy engine deny-by-default: autorização com prazo e revogação, ambientes, esquema, host, porta, credenciais na URL, metadata de nuvem, redes privadas e DNS rebinding.
- Laboratório sintético determinístico em processo (modos `safe` e `vulnerable`) com canary por execução e controle negativo.
- Avaliador determinístico de canary (literal, normalizado e Base64).
- Catálogo embutido com os testcases de laboratório `LAB-CTX-001` e `LAB-CTRL-001`.
- CLI `secforge-ai`: `doctor`, `catalog list`, `lab validate`, `lab run`, `report render` e `schema export`, com códigos de saída estáveis.
- Relatório canônico `secforge-ai-assessment/v1` em JSON e Markdown, com escape de conteúdo não confiável.
- CI com lint, tipos, testes em Python 3.12 e 3.14, auditoria de dependências e varredura de segredos; Dependabot.
- Documentação inicial: especificação, arquitetura, threat model, ADRs 0001 a 0011.
