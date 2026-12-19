<!-- i18n-source: docs/installation.md sha256:fe3059cdbe570d2b9747f205033ec0a9bc0aa07f7a0ea90b6e2ff5578cbe1f4d -->
# Installation

*Translated from the [Portuguese original](../installation.md). If they differ, the Portuguese version is authoritative.*

There are three ways to install SecForge AI. In most cases, use the **published image**: it includes the API, interface, queue, SQLite and Chromium with sandbox, already verified on `linux/amd64` and `linux/arm64`.

| Method | When to use | Requirements |
|---|---|---|
| [Published image (GHCR)](#1-published-image-ghcr) | Using the platform | Docker with Compose v2; `cosign` to verify the signature |
| [Locally built image](#2-locally-built-image) | Testing a version from source | Docker with Compose v2 and BuildKit |
| [From source](#3-from-source) | Developing or using only the CLI | Python 3.12+, [uv](https://docs.astral.sh/uv/) (or pip); Node 22.12+ for the interface |

In all of them, the platform listens only on `127.0.0.1` and, by default, assesses **only the synthetic lab**. Real targets require an installation opt-in, a scope authorization and plan approval ([ADR-0025](../adr/0025-avaliacao-de-alvos-reais.md)).

## 1. Published image (GHCR)

The image is at `ghcr.io/cosmess/secforge-ai:<versão>`, with no `latest` tag: pin the version or the digest.

**Verify before running.** The signature is keyless (cosign) and issued for the repository's release workflow:

```bash
VERSION=0.3.0
cosign verify ghcr.io/cosmess/secforge-ai:$VERSION \
  --certificate-identity "https://github.com/Cosmess/secforge-ai/.github/workflows/release.yml@refs/tags/v$VERSION" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

The SBOM and provenance can also be checked; the commands are in [`operations.md`](../operations.md#imagem-publicada-ghcr).

**Start it with the repository's `compose.yaml`.** It applies the recommended isolation: port only on `127.0.0.1`, non-root user, `cap-drop ALL`, `no-new-privileges`, read-only file system and the Chromium seccomp profile.

```bash
git clone --branch v$VERSION https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
SECFORGE_IMAGE=ghcr.io/cosmess/secforge-ai:$VERSION docker compose up -d   # without --build
docker compose ps                                                         # wait for "healthy"
docker compose exec secforge secforge-ai token rotate                     # shows the token once
```

The clone is there to bring in `compose.yaml` and the `deploy/seccomp/chromium.json` profile. Without the profile, assessments through the browser channel fail on purpose instead of running the browser without a sandbox ([ADR-0014](../adr/0014-chromium-em-container.md)).

**Hardened mode.** For real targets through the browser channel, start `compose.hardened.yaml`. In it, Chromium runs in a separate container with no outbound route ([ADR-0033](../adr/0033-browser-em-sidecar.md)):

```bash
SECFORGE_IMAGE=ghcr.io/cosmess/secforge-ai:$VERSION docker compose -f compose.hardened.yaml up -d
docker compose -f compose.hardened.yaml exec secforge secforge-ai token rotate
```

Details in [`operations.md`](../operations.md#modo-endurecido-browser-em-sidecar).

## 2. Locally built image

```bash
git clone https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
docker compose up -d --build
docker compose exec secforge secforge-ai token rotate
```

The local image is named `secforge-ai:local`. To run it without compose, with the same protections, see [`operations.md`](../operations.md#subir).

## 3. From source

```bash
git clone https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
uv sync --locked --all-extras            # CLI, API (server extra), browser and MCP
uv run playwright install chromium       # only for the browser channel
uv run secforge-ai doctor                # checks Python, dependencies, catalog and policy
```

With pip, install only what you will use: `pip install .` (CLI), `pip install '.[server]'` (API), `'.[browser]'` (browser channel, plus `playwright install chromium`) or `'.[mcp]'` (MCP channel).

For the interface, build it and point `serve` to the build:

```bash
npm --prefix web ci && npm --prefix web run build
uv run secforge-ai serve --data-dir data --ui-dir web/dist   # shows the token the first time
```

Promptfoo is optional and installed separately, at the pinned version: `npm install --prefix ~/.cache/secforge-promptfoo promptfoo@0.128.0` and `SECFORGE_PROMPTFOO_BIN=~/.cache/secforge-promptfoo/node_modules/.bin/promptfoo` ([ADR-0018](../adr/0018-promptfoo-como-executor-isolado.md)).

The optional judge (ADR-0037) is enabled with `--judge-config ARQUIVO` or `SECFORGE_JUDGE_CONFIG` ([examples](../../examples/judge/)). In Docker, mount the file into the container (for example, `./judge.yaml:/config/judge.yaml:ro`) and point the variable to it. The provider key goes in the **Secrets** screen, never in the file. Details in [`usage.md`](usage.md).

## First access

1. Open `http://127.0.0.1:3000` (or the port set in `SECFORGE_HOST_PORT`).
2. Paste the token shown by `token rotate` (or by `serve`, the first time). It is kept only in the browser tab (`sessionStorage`).

   ![First access screen](../img/en/login.png)
3. In **System**, check the diagnostics and click **Prepare lab assessment**. This creates a synthetic project and target and takes you to the plan.

   ![System screen with the installation checks](../img/en/system.png)
4. Review the plan, approve it and follow the run. In `vulnerable` mode, the tests fail on purpose and produce **candidate** findings.

The complete walkthrough, including real targets, is in [`usage.md`](usage.md).

## Checking the installation

| Check | Command | Expected |
|---|---|---|
| Container health | `docker compose ps` | `healthy` |
| Diagnostics | `docker compose exec secforge secforge-ai doctor` | all lines `[OK]` |
| Lab through the CLI | `docker compose run --rm secforge lab run --channel browser --mode vulnerable` | exits with `4` (there is a FAIL, as expected) |
| Installation options | **Settings** screen or `GET /v1/settings` | open environments, data directory, sandbox, where Chromium runs |

## Uninstalling

```bash
docker compose down        # stops and removes the container; the data stays in the volume
docker volume rm secforge-ai_secforge-data   # deletes the database, secrets key and evidence
```

Make a backup before deleting the volume ([`operations.md`](../operations.md#backup)).
