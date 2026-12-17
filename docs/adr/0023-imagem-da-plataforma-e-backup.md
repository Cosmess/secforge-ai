# ADR-0023: Imagem da plataforma, token fora dos logs e backup

- **Estado:** Aceito
- **Data:** 2026-12-17

## Contexto

O ADR-0005 prometeu uma imagem só, que sobe com um comando e já traz API, UI, fila, SQLite e Chromium. Até o M3c, a imagem trazia só a CLI. Para fechar o M3 faltavam três decisões:

- como a imagem serve a API sem ficar exposta na rede;
- como o operador recebe o token inicial (ADR-0021);
- como salvar e recuperar banco, chave de segredos (ADR-0019) e evidências.

## Decisão

**Imagem.** Um estágio `node:24.24.0-trixie-slim` (fixado por digest) gera a UI com `npm ci --ignore-scripts` e `npm run build`. Só o `dist/` estático vai para a imagem final, que não tem Node. O estágio Python instala os extras `browser` e `server` a partir do `uv.lock`. A imagem final:

- define `SECFORGE_DATA_DIR=/data` (volume, 0700, uid 10001) e `SECFORGE_UI_DIR=/opt/secforge/ui`;
- roda `CMD serve`, escutando em `0.0.0.0:3000` só dentro do contêiner;
- tem `HEALTHCHECK` em `/v1/health`;
- mantém `ENTRYPOINT secforge-ai`, de modo que `docker run ... lab run` continua funcionando.

**Exposição.** O `compose.yaml` publica a porta só em `127.0.0.1`. A allowlist de `Host` (ADR-0021) continua aceitando apenas `127.0.0.1` e `localhost`: um acesso pela rede, com outro `Host`, recebe 421 mesmo que alguém publique a porta em `0.0.0.0`.

**Token.** Logs de contêiner persistem (`docker logs`, drivers de log, coletores). Por isso a imagem define `SECFORGE_PRINT_TOKEN=0`: o `serve` não emite o token e só orienta o operador a rodar `docker compose exec secforge secforge-ai token rotate`. O token é mostrado uma vez, no terminal de quem o pediu. Fora do Docker, o padrão segue sendo mostrar o token na primeira execução.

**Backup** (`secforge-ai db backup`, `secforge.store.backup`). Gera um `.tar.gz` com modo 0600, sem sobrescrever arquivo existente. O conteúdo:

- `secforge.db`: cópia feita pela API de backup do SQLite. É consistente com o servidor no ar e inclui o que estiver no WAL;
- `secret.key`: incluída por padrão, com aviso de que o arquivo decifra todos os segredos. `--exclude-key` deixa a chave de fora, para guardá-la em outro lugar;
- `evidence/`: links simbólicos são recusados;
- `manifest.json`: formato, versão, revisão do banco, `key_id` e SHA-256 de cada arquivo.

O backup falha se o banco não estiver inicializado ou se houver segredo cifrado com outra chave (seria irrecuperável). Aceita `-` para escrever no stdout: `docker compose exec -T secforge secforge-ai db backup - > backup.tar.gz`.

**Restauração** (`secforge-ai db restore`). A ordem é:

1. Só escreve em diretório vazio ou inexistente. Nunca mescla com dados existentes.
2. Recusa tipo de membro que não seja arquivo ou diretório, e nome fora de `manifest.json`, `secforge.db`, `secret.key` e `evidence/`. Extrai com o filtro `data` do `tarfile`, que recusa caminho absoluto, `..` e links, num diretório temporário.
3. Exige que o conteúdo bata exatamente com o manifesto e confere cada SHA-256.
4. Confere o `key_id` da chave (do arquivo ou de `--key-file`) com o do manifesto.
5. Migra o banco para a revisão atual, o que permite restaurar backup de versão anterior.
6. Só então move os arquivos para o destino, com 0700 e 0600.

Aceita `-` para ler do stdin. Qualquer falha deixa o destino intocado.

## Alternativas consideradas

- **Copiar o arquivo `.db` direto:** com o servidor no ar, perde o que ainda está no WAL ou gera cópia inconsistente. A API de backup do SQLite resolve isso sem parar o serviço.
- **Imprimir o token no log da imagem**, como fora do Docker: simples, mas deixa a credencial em logs que sobrevivem ao contêiner.
- **Backup sem a chave por padrão:** mais seguro, mas quem perde o volume perde também os segredos, e restaurar passa a exigir dois artefatos. Preferimos incluir a chave, avisar e oferecer `--exclude-key`.
- **Backup cifrado com senha:** fora do escopo agora. O arquivo é tratado como segredo, e o operador pode cifrá-lo com a ferramenta que já usa (age, gpg).
- **Restaurar sobre dados existentes:** risco de misturar bancos e chaves. Exigimos destino vazio.
- **Node na imagem final:** desnecessário para servir arquivos estáticos e aumentaria a superfície. Promptfoo continua opcional (ADR-0018).

## Consequências

- O operador sobe a plataforma com `docker compose up -d` e gera o token com um `exec`.
- O backup carrega a chave por padrão e precisa ser guardado como segredo; o aviso aparece em toda execução.
- Restauração entre versões depende das migrações Alembic serem só para frente. Downgrade de banco restaurado não é suportado.
- O CI verifica no Docker, em `scripts/smoke_platform.sh`:
  - saúde e porta em loopback;
  - token ausente dos logs;
  - UI com CSP;
  - avaliação pelo canal browser via API;
  - backup com o servidor no ar e restauração num volume novo.
- Imagem publicada em registry, SBOM, assinatura e arm64 testado separadamente ficam para o M5. O modo endurecido, com browser em sidecar, fica para o M7.
