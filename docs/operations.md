# Operação da plataforma local

Guia para subir, acessar, salvar e recuperar a plataforma. As decisões por trás estão no [ADR-0023](adr/0023-imagem-da-plataforma-e-backup.md). Os comandos com `docker compose` são executados na raiz do repositório.

## Subir

```bash
docker compose up -d --build
docker compose ps                    # espere STATUS "healthy"
```

A API e a UI ficam em `http://127.0.0.1:3000`. A porta é publicada só em `127.0.0.1`, e a API recusa (421) requisições com outro `Host`. Para usar outra porta local, defina `SECFORGE_HOST_PORT=3100 docker compose up -d`. Não publique a porta em `0.0.0.0`: a plataforma não foi feita para ficar exposta na rede.

Sem compose:

```bash
docker build -t secforge-ai:local .
docker volume create secforge-data
docker run -d --name secforge --init --read-only \
  --tmpfs /tmp --tmpfs /home/secforge --shm-size 256m \
  --cap-drop ALL --security-opt no-new-privileges \
  --security-opt seccomp="$PWD/deploy/seccomp/chromium.json" \
  -p 127.0.0.1:3000:3000 -v secforge-data:/data \
  secforge-ai:local
```

O perfil seccomp é o que permite ao Chromium usar o próprio sandbox ([ADR-0014](adr/0014-chromium-em-container.md)). Sem ele, avaliações pelo canal browser falham de propósito.

## Modo endurecido (browser em sidecar)

Recomendado para alvos reais pelo canal browser ([ADR-0033](adr/0033-browser-em-sidecar.md)). O Chromium roda no serviço `browser`, numa rede interna sem rota para fora, e só alcança o egress proxy da aplicação, com credencial por sessão:

```bash
docker compose -f compose.hardened.yaml up -d --build
docker compose -f compose.hardened.yaml ps                       # os dois serviços "healthy"
docker compose -f compose.hardened.yaml exec secforge secforge-ai token rotate
```

| Serviço | Redes | O que roda |
|---|---|---|
| `secforge` | `egress` e `browser` | API, UI, fila, SQLite e egress proxy; seccomp padrão do Docker, sem Chromium |
| `browser` | só `browser` (interna) | `secforge-ai browser-server`: Chromium headless com sandbox e o perfil seccomp do ADR-0014; sem porta publicada e sem volume de dados |

A tela **Configurações** mostra "Onde roda o Chromium: sidecar (modo endurecido)", e cada relatório do canal browser registra isso. Se o sidecar parar, as avaliações pelo navegador falham com uma mensagem clara; elas nunca caem para um Chromium local. O `scripts/smoke_hardened.sh` confere tudo isso, e o CI o roda nas duas arquiteturas.

Os mesmos comandos de token, backup e restauração valem trocando `docker compose` por `docker compose -f compose.hardened.yaml`. O volume de dados tem o mesmo nome nos dois arquivos, então dá para alternar entre os modos sem perder dados (pare um antes de subir o outro).

## Alvos reais (opt-in)

Por padrão, a instalação só avalia o laboratório. Para liberar staging ou produção autorizada, passe a variável ao subir (o `compose.yaml` a repassa ao container; no `docker run`, use `-e`):

```bash
SECFORGE_ALLOWED_ENVIRONMENTS=staging docker compose up -d      # ou "staging production"
docker compose logs secforge | grep -i ambiente                 # confira o aviso
```

Fora do Docker, use `secforge-ai serve --allow-environment staging`. A cada início, o servidor avisa no log quais ambientes estão abertos, e a tela Sistema mostra a mesma lista. Para fechar de novo, remova a variável e recrie o container.

Cada avaliação continua exigindo uma autorização de escopo vigente, do próprio alvo, e a aprovação do plano pelo hash ([ADR-0025](adr/0025-avaliacao-de-alvos-reais.md)). Alvos em redes privadas só são alcançáveis com `allow_private_networks` na autorização, e o container precisa ter rota até eles.

## Token de acesso

Por padrão, a imagem não escreve o token nos logs. Gere-o assim:

```bash
docker compose exec secforge secforge-ai token rotate
```

O token aparece uma única vez. Cole-o na tela de entrada da UI ou envie-o em `Authorization: Bearer <token>`. Rodar o comando de novo revoga o token anterior. Ele também serve para trocar um token que vazou.

## Onde ficam os dados

No volume `secforge-data`, montado em `/data`:

| Arquivo | Conteúdo | Permissão |
|---|---|---|
| `secforge.db` (+ `-wal`, `-shm`) | Banco SQLite em WAL | 0600 |
| `secret.key` | Chave AES-256 dos segredos ([ADR-0019](adr/0019-armazenamento-de-segredos.md)) | 0600 |
| `evidence/` | Evidências sanitizadas das avaliações | 0700 / 0600 |

O banco e a chave andam juntos. Sem a chave, os segredos guardados não podem ser lidos e a plataforma recusa criar uma chave nova silenciosamente.

## Backup

Pode rodar com o servidor no ar: a cópia usa a API de backup do SQLite.

```bash
docker compose exec -T secforge secforge-ai db backup - > secforge-backup.tar.gz
chmod 600 secforge-backup.tar.gz
```

O arquivo contém o banco, a `secret.key`, as evidências e um `manifest.json` com o SHA-256 de cada arquivo. **Ele decifra todos os segredos: guarde-o como um segredo.** Para deixar a chave de fora e guardá-la em outro lugar:

```bash
docker compose exec -T secforge secforge-ai db backup - --exclude-key > secforge-backup.tar.gz
docker compose exec -T secforge cat /data/secret.key > secret.key && chmod 600 secret.key
```

Fora do Docker: `secforge-ai db backup backup.tar.gz --data-dir data`.

## Restauração

A restauração só escreve num diretório de dados vazio. Antes de mover qualquer arquivo para o destino, ela confere os hashes do manifesto e a chave, e migra o banco para a versão atual. Para restaurar num volume novo:

```bash
docker compose down
docker volume create secforge-restored
docker run --rm -i -v secforge-restored:/data secforge-ai:local db restore - < secforge-backup.tar.gz
```

Se o backup foi feito com `--exclude-key`, monte a chave e informe `--key-file`:

```bash
docker run --rm -i -v secforge-restored:/data -v "$PWD/secret.key:/keys/secret.key:ro" \
  secforge-ai:local db restore - --key-file /keys/secret.key < secforge-backup.tar.gz
```

Para voltar a usar o volume padrão do compose, apague-o e restaure nele. **Isso descarta os dados atuais**, então faça um backup antes:

```bash
docker compose down
docker volume rm secforge-ai_secforge-data      # nome: <projeto>_secforge-data
docker volume create secforge-ai_secforge-data
docker run --rm -i -v secforge-ai_secforge-data:/data secforge-ai:local db restore - < secforge-backup.tar.gz
docker compose up -d
```

O token restaurado é o mesmo do backup. Se quiser, troque-o com `token rotate`.

## Imagem publicada (GHCR)

A partir da primeira release, a imagem fica em `ghcr.io/cosmess/secforge-ai:<versão>` para `linux/amd64` e `linux/arm64`. As duas arquiteturas são construídas e verificadas em runners nativos antes do push ([ADR-0031](adr/0031-imagens-multiarquitetura-sbom-e-assinatura.md)). Não há tag `latest`: fixe a versão ou o digest.

Antes de rodar, verifique a assinatura (cosign keyless, emitida para o workflow de release):

```bash
VERSION=0.2.0   # a versão que vai usar
cosign verify ghcr.io/cosmess/secforge-ai:$VERSION \
  --certificate-identity "https://github.com/Cosmess/secforge-ai/.github/workflows/release.yml@refs/tags/v$VERSION" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
# SBOM SPDX de uma arquitetura: a atestação fica no digest da arquitetura, não no índice da tag
ARCH=amd64   # ou arm64
DIGEST=$(docker buildx imagetools inspect ghcr.io/cosmess/secforge-ai:$VERSION \
  --format "{{range .Manifest.Manifests}}{{if eq .Platform.Architecture \"$ARCH\"}}{{.Digest}}{{end}}{{end}}")
cosign verify-attestation --type spdxjson ghcr.io/cosmess/secforge-ai@$DIGEST \
  --certificate-identity "https://github.com/Cosmess/secforge-ai/.github/workflows/release.yml@refs/tags/v$VERSION" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com > /dev/null
# Proveniência do build (SLSA), exigindo o workflow de release e a tag da versão:
gh attestation verify oci://ghcr.io/cosmess/secforge-ai:$VERSION --repo Cosmess/secforge-ai \
  --signer-workflow Cosmess/secforge-ai/.github/workflows/release.yml --source-ref refs/tags/v$VERSION
```

Para usar a imagem publicada com o `compose.yaml`, defina `SECFORGE_IMAGE=ghcr.io/cosmess/secforge-ai:$VERSION` e rode `docker compose up -d` sem `--build`.

## Atualizar

```bash
git pull && docker compose up -d --build
```

O `serve` migra o banco ao iniciar. Faça um backup antes de atualizar: as migrações só vão para frente.

## Problemas comuns

| Sintoma | Causa provável |
|---|---|
| `421 Misdirected Request` | Acesso por um nome que não é `127.0.0.1` nem `localhost` |
| `401` em tudo | Token ausente ou revogado; gere outro com `token rotate` |
| Avaliação browser falha com "não iniciou com sandbox" | Contêiner sem o perfil seccomp `deploy/seccomp/chromium.json` |
| Avaliação browser falha com "o browser do modo endurecido não respondeu" | Serviço `browser` do `compose.hardened.yaml` parado ou `unhealthy` |
| `chave de segredos não encontrada` | Volume sem `secret.key` mas com segredos no banco; restaure a chave do backup |
| Restauração diz "não está vazio" | O destino já tem dados; use um volume novo |
| Contêiner `unhealthy` | Veja `docker compose logs secforge` |
| `403` "inicie o servidor com --allow-environment" | O ambiente do alvo não foi liberado na instalação; veja "Alvos reais (opt-in)" |
