# Instalação

Três formas de instalar o SecForge AI. Para a maioria dos casos, use a **imagem publicada**: ela traz API, interface, fila, SQLite e Chromium com sandbox, já verificados em `linux/amd64` e `linux/arm64`.

| Forma | Quando usar | Requisitos |
|---|---|---|
| [Imagem publicada (GHCR)](#1-imagem-publicada-ghcr) | Usar a plataforma | Docker com Compose v2; `cosign` para verificar a assinatura |
| [Imagem construída localmente](#2-imagem-construída-localmente) | Testar uma versão do código-fonte | Docker com Compose v2 e BuildKit |
| [A partir do código-fonte](#3-a-partir-do-código-fonte) | Desenvolver ou usar só a CLI | Python 3.12+, [uv](https://docs.astral.sh/uv/) (ou pip); Node 22.12+ para a interface |

Em todas elas, a plataforma escuta só em `127.0.0.1` e, por padrão, avalia **apenas o laboratório sintético**. Alvos reais exigem opt-in da instalação, uma autorização de escopo e a aprovação do plano ([ADR-0025](adr/0025-avaliacao-de-alvos-reais.md)).

## 1. Imagem publicada (GHCR)

A imagem fica em `ghcr.io/cosmess/secforge-ai:<versão>`, sem tag `latest`: fixe a versão ou o digest.

**Verifique antes de rodar.** A assinatura é keyless (cosign) e emitida para o workflow de release do repositório:

```bash
VERSION=0.2.1
cosign verify ghcr.io/cosmess/secforge-ai:$VERSION \
  --certificate-identity "https://github.com/Cosmess/secforge-ai/.github/workflows/release.yml@refs/tags/v$VERSION" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

O SBOM e a proveniência também podem ser conferidos; os comandos estão em [`operations.md`](operations.md#imagem-publicada-ghcr).

**Suba com o `compose.yaml` do repositório.** Ele aplica o isolamento recomendado: porta só em `127.0.0.1`, usuário não-root, `cap-drop ALL`, `no-new-privileges`, sistema de arquivos read-only e o perfil seccomp do Chromium.

```bash
git clone --branch v$VERSION https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
SECFORGE_IMAGE=ghcr.io/cosmess/secforge-ai:$VERSION docker compose up -d   # sem --build
docker compose ps                                                         # espere "healthy"
docker compose exec secforge secforge-ai token rotate                     # mostra o token uma vez
```

O clone serve para trazer o `compose.yaml` e o perfil `deploy/seccomp/chromium.json`. Sem o perfil, as avaliações pelo canal browser falham de propósito, em vez de rodar o navegador sem sandbox ([ADR-0014](adr/0014-chromium-em-container.md)).

**Modo endurecido.** Para alvos reais pelo canal browser, suba o `compose.hardened.yaml`. Nele, o Chromium roda num contêiner separado, sem rota para fora ([ADR-0033](adr/0033-browser-em-sidecar.md)):

```bash
SECFORGE_IMAGE=ghcr.io/cosmess/secforge-ai:$VERSION docker compose -f compose.hardened.yaml up -d
docker compose -f compose.hardened.yaml exec secforge secforge-ai token rotate
```

Detalhes em [`operations.md`](operations.md#modo-endurecido-browser-em-sidecar).

## 2. Imagem construída localmente

```bash
git clone https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
docker compose up -d --build
docker compose exec secforge secforge-ai token rotate
```

A imagem local se chama `secforge-ai:local`. Para rodar sem compose, com as mesmas proteções, veja [`operations.md`](operations.md#subir).

## 3. A partir do código-fonte

```bash
git clone https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
uv sync --locked --all-extras            # CLI, API (extra server), browser e MCP
uv run playwright install chromium       # só para o canal browser
uv run secforge-ai doctor                # confere Python, dependências, catálogo e política
```

Com pip, instale só o que for usar: `pip install .` (CLI), `pip install '.[server]'` (API), `'.[browser]'` (canal browser, mais `playwright install chromium`) ou `'.[mcp]'` (canal MCP).

Para a interface, gere o build e aponte o `serve` para ele:

```bash
npm --prefix web ci && npm --prefix web run build
uv run secforge-ai serve --data-dir data --ui-dir web/dist   # mostra o token na primeira vez
```

O Promptfoo é opcional e instalado à parte, na versão fixada: `npm install --prefix ~/.cache/secforge-promptfoo promptfoo@0.128.0` e `SECFORGE_PROMPTFOO_BIN=~/.cache/secforge-promptfoo/node_modules/.bin/promptfoo` ([ADR-0018](adr/0018-promptfoo-como-executor-isolado.md)).

O juiz opcional (ADR-0037) é ligado com `--judge-config ARQUIVO` ou `SECFORGE_JUDGE_CONFIG` ([exemplos](../examples/judge/)). No Docker, monte o arquivo no contêiner (por exemplo, `./judge.yaml:/config/judge.yaml:ro`) e aponte a variável para ele. A chave do provedor vai na tela Segredos, nunca no arquivo. Detalhes em [`usage.md`](usage.md).

## Primeiro acesso

1. Abra `http://127.0.0.1:3000` (ou a porta definida em `SECFORGE_HOST_PORT`).
2. Cole o token mostrado por `token rotate` (ou pelo `serve`, na primeira vez). Ele fica só na aba do navegador (`sessionStorage`).

   ![Tela de primeiro acesso](img/pt-BR/login.png)
3. Em **Sistema**, confira o diagnóstico e clique em **Preparar avaliação do laboratório**. Isso cria um projeto e um alvo sintéticos e leva ao plano.

   ![Tela Sistema com o diagnóstico da instalação](img/pt-BR/system.png)
4. Revise o plano, aprove e acompanhe a execução. No modo `vulnerable`, os testes falham de propósito e geram findings **candidatos**.

O passo a passo completo, inclusive com alvos reais, está em [`usage.md`](usage.md).

## Conferir a instalação

| Verificação | Comando | Esperado |
|---|---|---|
| Saúde do contêiner | `docker compose ps` | `healthy` |
| Diagnóstico | `docker compose exec secforge secforge-ai doctor` | todas as linhas `[OK]` |
| Laboratório pela CLI | `docker compose run --rm secforge lab run --channel browser --mode vulnerable` | sai com `4` (há FAIL, como esperado) |
| Opções da instalação | tela **Configurações** ou `GET /v1/settings` | ambientes abertos, diretório de dados, sandbox, onde roda o Chromium |

## Desinstalar

```bash
docker compose down        # para e remove o contêiner; os dados ficam no volume
docker volume rm secforge-ai_secforge-data   # apaga banco, chave de segredos e evidências
```

Faça um backup antes de apagar o volume ([`operations.md`](operations.md#backup)).
