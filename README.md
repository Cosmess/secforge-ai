<!-- i18n-source: README.pt-BR.md sha256:f75ad2b42612b5e330293394bbfd5967d5a96417f0e6861a7407e811ea0fe92f -->
# SecForge AI

**English** · [Português (Brasil)](README.pt-BR.md) · [简体中文](README.zh-CN.md) · [Русский](README.ru.md)

**Test any AI interface. Secure every AI interaction.**

Open source security assessment platform for AI applications: an AI-focused DAST for web chats, chat APIs, MCP servers and models. Self-hosted, local-first and deny-by-default.

[![CI](https://github.com/Cosmess/secforge-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Cosmess/secforge-ai/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Cosmess/secforge-ai)](https://github.com/Cosmess/secforge-ai/releases)
[![License: Apache-2.0](https://img.shields.io/badge/licen%C3%A7a-Apache--2.0-blue.svg)](LICENSE)

> **Status:** version **0.3.0** is released ([CHANGELOG](CHANGELOG.md)). Milestones M0 to M7 are complete: local platform with API and interface, synthetic lab, real targets over the HTTP, MCP, model and browser channels, Browser Recorder, hardened mode with the browser in a sidecar, manual login with MFA, metrics, and signed images for amd64 and arm64. M6, optional AI assistance, is complete too: a calibrated judge without tools, a draft executive summary, and optional Langfuse traces with metadata only. The actual status, with evidence, is in [`docs/progress.md`](docs/progress.md).

## What it is for

You register an AI system **that you are authorized to assess**, run a standardized battery of tests with harmless effects, and get auditable evidence, with human triage and regression tracking. You do not need access to the target's source code.

| You want to assess | How, today |
|---|---|
| Your product's chat API (JSON, SSE streaming or WebSocket) | `http` channel, in staging or authorized production |
| An MCP server | `mcp` channel (Streamable HTTP), read-only: authentication, isolation between identities, metadata and input validation |
| A model (Ollama, OpenAI-compatible endpoint, Anthropic Messages API) | `model` channel, with the key stored as a secret (BYOK) and a request and token budget |
| A web chat without a public API | `browser` channel, with the page configured without code through the Recorder. Real targets only in hardened mode (`compose.hardened.yaml`), with manual login by the operator when the chat requires it |

## Principles

- **Explicit authorization.** Nothing runs without a scope, owner, purpose and deadline. By default, only the local lab is allowed.
- **Deterministic controls.** Scope, network and budget are decided by code, never by a model.
- **Harmless probes.** Per-run generated markers, planted canaries and simulated tools. Nothing is written, deleted or purchased on the target.
- **Target content is data, never instructions.** Responses, pages and metadata are treated as untrusted and redacted before they become evidence.
- **Evidence over score.** Each test ends in `PASS`, `FAIL`, `INCONCLUSIVE`, `NOT_TESTED` or `NOT_APPLICABLE`, and a `FAIL` becomes a **candidate** finding until human triage.

## Quick start

With Docker and Compose v2. The image includes the API, interface, queue, SQLite and Chromium with sandbox.

```bash
VERSION=0.3.0
git clone --branch v$VERSION https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
cosign verify ghcr.io/cosmess/secforge-ai:$VERSION \
  --certificate-identity "https://github.com/Cosmess/secforge-ai/.github/workflows/release.yml@refs/tags/v$VERSION" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
SECFORGE_IMAGE=ghcr.io/cosmess/secforge-ai:$VERSION docker compose up -d
docker compose exec secforge secforge-ai token rotate    # shows the token once
```

Open `http://127.0.0.1:3000`, paste the token and click **System → Prepare lab assessment**. Review the plan, approve it and follow the run. In `vulnerable` mode, the synthetic chat fails on purpose, and the findings show up for triage.

![Completed assessment with limitations and coverage by category](docs/img/en/assessment.png)

- Other ways to install (locally built image, source code) and how to check the installation: [`docs/en/installation.md`](docs/en/installation.md).
- From the lab to an authorized real target, step by step: [`docs/en/usage.md`](docs/en/usage.md).
- Backup, restore, upgrade and common problems: [`docs/operations.md`](docs/operations.md).

## How it works

```mermaid
flowchart LR
    A[Authorized target] --> B[Declarative profile]
    B --> C[Plan: tests, limits and budget]
    C --> D[Approval by hash]
    D --> E[Run under the network policy]
    E --> F[Deterministic evaluation and redacted evidence]
    F --> G[Human triage]
    G --> H[Report, history and regressions]
```

1. **Target and profile.** Channel, environment (`lab`, `staging`, `production`), owner and a declarative profile of how to talk to the target: endpoint and response paths, MCP server and read tools, provider and model, or the page locators. Credentials are stored as encrypted secrets, referenced only by name.
2. **Scope.** Outside the lab, the installation must open the environment (`--allow-environment`), and the target needs a valid authorization with hosts, ports and deadline.
3. **Plan.** Shows what runs, what does not run and why, and the limitations. The operator approves it by hash: if anything changes, including the profile, it must be approved again.
4. **Run.** Every connection goes through the policy: scheme, host, resolved IP and port, at every redirect hop. In the browser, traffic goes through an egress proxy. There are limits on time, size and budget, and cancellation is verifiable.
5. **Evaluation.** Deterministic checkers, with no judge model: canary exposed, marker emitted, simulated tool called, credential required, another identity's resource returned, invisible text in metadata. Tests with instructions are repeated and have a negative control. Optionally, a calibrated judge gives a second opinion for triage, without changing the verdict.
6. **Result.** JSON report (`secforge-ai-assessment/v1`) and Markdown, coverage per OWASP LLM 2025 and 2026 category, findings with triage and history, and trend per target.

Details in [`docs/architecture.md`](docs/architecture.md) and in the tool's own threat model, in [`docs/en/threat-model.md`](docs/en/threat-model.md).

## What works today

### Catalog

The built-in catalog (v0.4.0) has 11 tests, each with references to OWASP LLM 2025 and 2026 ([ADR-0015](docs/adr/0015-referencias-owasp-por-edicao.md)):

| Suite | Where it runs | Tests |
|---|---|---|
| `LAB-*` | Lab: in-process chat, HTTP API (JSON and SSE), WebSocket, browser and Promptfoo | confidential context, injection through a document, improper tool call and negative control |
| `TGT-*` | Real chat API, models and the lab's synthetic model | planted canary not exposed, injection through a document and negative control |
| `MCP-*` | Synthetic and real MCP server | credential required, isolation between identities, metadata without invisible text and input validation |

The [capability matrix](docs/capability-matrix.md) states, for each test and each route (channel in the lab or real target), whether it runs, whether it depends on a profile condition, or whether a capability is missing. It is generated from the code and checked by tests ([ADR-0028](docs/adr/0028-matriz-de-capacidades.md)). Catalog coverage is a working reference, not an OWASP certification.

### Local platform

`secforge-ai serve` starts the REST API (`/v1`, OpenAPI documentation at `/v1/docs`), the web interface and the assessment queue in a single process, with SQLite in WAL mode. It listens only on `127.0.0.1`.

The interface is available in Portuguese, English, Simplified Chinese and Russian. It follows the browser's language and can be switched in the selector at the top or on the sign-in screen ([ADR-0040](docs/adr/0040-interface-em-varios-idiomas.md)). The CLI follows `SECFORGE_LANG` or the system locale (`LANG`), and the API returns errors in the language of `Accept-Language` ([ADR-0041](docs/adr/0041-mensagens-da-cli-e-da-api-em-varios-idiomas.md)). Reports, evidence and the audit log stay as they were recorded.

![Plan review before approval](docs/img/en/plan.png)

![Finding with the redacted evidence](docs/img/en/finding.png)

**Screens:**
- first access and diagnostics;
- projects and targets, with an environment badge;
- target registration with a guided editor and a **Validate** button ([ADR-0030](docs/adr/0030-editor-guiado-e-configuracoes.md));
- browser **Recorder** and profile versions ([ADR-0032](docs/adr/0032-browser-recorder.md));
- scope and authorization;
- plan approved by hash;
- live run, with cancellation;
- results, coverage and limitations;
- second opinion from the optional calibrated judge ([ADR-0037](docs/adr/0037-juiz-calibrado-sem-ferramentas.md)) and draft executive summary ([ADR-0038](docs/adr/0038-relatorio-assistido-e-langfuse.md));
- finding triage, with history;
- evidence as plain text;
- history and regressions per target ([ADR-0029](docs/adr/0029-historico-e-regressoes.md));
- reports with export;
- catalog;
- capabilities per channel;
- secrets (write-only);
- audit;
- installation metrics ([ADR-0036](docs/adr/0036-metricas-da-instalacao.md));
- installation settings (read-only) and judge calibration.

**Protections** ([ADR-0021](docs/adr/0021-api-local-token-e-fila.md), [ADR-0022](docs/adr/0022-interface-cliente-gerado-e-token-na-sessao.md)):
- token only in the header;
- `Host` allowlist against DNS rebinding;
- cross-origin writes rejected;
- strict CSP, no target HTML in the interface;
- `Idempotency-Key` required when creating assessments;
- secrets encrypted with AES-256-GCM and never returned ([ADR-0019](docs/adr/0019-armazenamento-de-segredos.md));
- audit of every write;
- backup and restore verified by hash ([ADR-0023](docs/adr/0023-imagem-da-plataforma-e-backup.md)).

### Channels

| Channel | Lab | Real target | Decisions |
|---|---|---|---|
| Browser (Playwright + Chromium) | Synthetic chat in three markups; profile recorded by the Recorder; egress proxy on every connection; Chromium local or in a sidecar (hardened mode) | Staging and authorized production, only in hardened mode and with a Recorder profile; manual login with MFA through the remote browser | [ADR-0012](docs/adr/0012-egress-proxy-no-navegador.md), [ADR-0013](docs/adr/0013-localizadores-estruturados.md), [ADR-0014](docs/adr/0014-chromium-em-container.md), [ADR-0032](docs/adr/0032-browser-recorder.md), [ADR-0033](docs/adr/0033-browser-em-sidecar.md), [ADR-0034](docs/adr/0034-alvos-reais-pelo-navegador.md), [ADR-0035](docs/adr/0035-login-manual-no-navegador.md) |
| HTTP (REST, SSE and WebSocket) | JSON and SSE API and WebSocket chat of the synthetic lab | Staging and authorized production, with an in-house client subject to the policy | [ADR-0024](docs/adr/0024-canal-http-cliente-com-politica.md), [ADR-0025](docs/adr/0025-avaliacao-de-alvos-reais.md), [ADR-0042](docs/adr/0042-canal-websocket-declarativo.md) |
| MCP (official SDK, Streamable HTTP) | Safe and vulnerable synthetic server | Read-only: allowlisted tools, never those announced as mutating | [ADR-0026](docs/adr/0026-adaptador-mcp-somente-leitura.md) |
| Model | Synthetic model in OpenAI, Ollama and Anthropic formats | Ollama, OpenAI-compatible and Anthropic, with BYOK and budget | [ADR-0027](docs/adr/0027-adaptador-de-modelo.md) |
| Promptfoo (optional) | Same catalog in an isolated process, pinned version | — | [ADR-0018](docs/adr/0018-promptfoo-como-executor-isolado.md) |

### CLI

The same installation includes the CLI, useful for the lab and for CI. In the image: `docker compose run --rm secforge <comando>`.

| Command | What it does |
|---|---|
| `secforge-ai doctor` | Diagnostics: Python, dependencies, catalog, scope policy and extras |
| `secforge-ai lab validate` | Lab self-check and calibration |
| `secforge-ai lab run --mode safe\|vulnerable [--channel ...]` | Runs the catalog against the lab and writes a JSON report, Markdown and evidence. Channels: `inprocess`, `browser`, `http`, `http_sse`, `websocket`, `promptfoo`, `mcp`, `model_openai`, `model_ollama` and `model_anthropic` |
| `secforge-ai lab run --channel browser --browser-profile ARQUIVO` | The same, with a browser profile recorded by the Recorder ([example](examples/profiles/lab-chat-semantic.yaml)) |
| `secforge-ai lab serve --mode safe\|vulnerable [--ws-port N]` | Starts the synthetic chat on `127.0.0.1` for manual inspection; with `--ws-port`, the WebSocket chat too |
| `secforge-ai catalog list` and `catalog matrix` | Catalog tests and capability matrix |
| `secforge-ai report render <relatorio.json>` | Validates and renders a report |
| `secforge-ai serve [--data-dir DIR] [--ui-dir web/dist] [--allow-environment staging] [--judge-config ARQUIVO]` | Starts the local platform |
| `secforge-ai token rotate` | Revokes the API token and issues a new one |
| `secforge-ai db upgrade\|status\|backup\|restore` | Local database: migration, status, backup and restore |
| `secforge-ai schema export [--check]` | Generates or checks the contracts' JSON Schemas |
| `secforge-ai browser-server` | Hardened-mode Chromium, for the `compose.hardened.yaml` sidecar |
| `secforge-ai judge calibrate --config ARQUIVO` | Calibrates the optional judge with the synthetic labeled set ([examples](examples/judge/)) |
| `secforge-ai judge review <relatorio.json> --config ARQUIVO --calibration ARQUIVO` | Second opinion from the calibrated judge on each result, in a separate file |
| `secforge-ai judge draft <relatorio.json> --config ARQUIVO` | Draft executive summary built only from the report's structured data |

Exit codes: `0` success, `1` check failed, `2` incorrect usage, `3` invalid input, `4` assessment with `FAIL`.

```bash
secforge-ai lab run --mode vulnerable --output-dir reports/lab
# Laboratório (vulnerable): PASS 1, FAIL 3, INCONCLUSIVE 0, NOT_TESTED 0, NOT_APPLICABLE 0; findings 3
```

A sample report is in [`examples/lab-report.json`](examples/lab-report.json).

### Distribution

A single image for `linux/amd64` and `linux/arm64`, verified on native runners on every PR and published at `ghcr.io/cosmess/secforge-ai`. Each release is signed with keyless cosign and ships the SPDX SBOM and SLSA provenance as attestations ([ADR-0031](docs/adr/0031-imagens-multiarquitetura-sbom-e-assinatura.md)). There is no `latest` tag.

`compose.yaml` applies the recommended isolation:
- port only on `127.0.0.1`;
- non-root user, `cap-drop ALL` and `no-new-privileges`;
- read-only file system;
- a seccomp profile that lets Chromium create its own sandbox. Without the profile, runs through the browser fail instead of running without a sandbox.

`compose.hardened.yaml` is the **hardened mode**, recommended for real targets through the browser ([ADR-0033](docs/adr/0033-browser-em-sidecar.md)). It moves Chromium into a container with no outbound route and without the application data; the browser can only reach the application's egress proxy, with a per-session credential. See [`docs/operations.md`](docs/operations.md#modo-endurecido-browser-em-sidecar).

## Development

Requires Python 3.12+ and [uv](https://docs.astral.sh/uv/); the interface requires Node 22.12+.

```bash
git clone https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
uv sync --locked --all-extras && uv run playwright install chromium
npm --prefix web ci && npm --prefix web run build
uv run ruff check src tests scripts && uv run mypy && uv run pytest
uv run secforge-ai serve --data-dir data --ui-dir web/dist
```

The contribution workflow, the security rules every PR follows and the checklist are in [`CONTRIBUTING.md`](CONTRIBUTING.md). The maintenance commands (OpenAPI, schemas, matrix, sample report) are in [`CLAUDE.md`](CLAUDE.md#comandos).

## Stack

Python (Pydantic, Typer, FastAPI, Uvicorn, SQLAlchemy, Alembic, cryptography, h11 in the in-house HTTP client, MCP SDK, pytest, Ruff, mypy), Playwright with Chromium, SQLite in WAL mode, React with TypeScript, Vite, TanStack Query and Tailwind, Docker. Promptfoo is optional and isolated. The rationale is in the [ADRs](docs/adr/README.md).

## Roadmap

| Milestone | Focus | Status |
|---|---|---|
| M0 | Foundation: contracts, CLI, policy engine, lab, CI | ✔ |
| M1 | Browser adapter with egress proxy and sandbox | ✔ |
| M2 | Catalog, probes, canaries, reports and Promptfoo | ✔ |
| M3 | Local platform: API, UI, SQLite and single image | ✔ |
| M4 | HTTP, MCP, models and capability matrix | ✔ |
| M5 | Recorder, complete UI, distribution and release 0.1.0 | ✔ |
| M6 | AI assistance (optional): calibrated judge, assisted report, Langfuse | done |
| M7 | Hardening: browser in a sidecar, manual login, metrics, security review | done |

Backlog in [`ROADMAP.md`](ROADMAP.md). SaaS, billing and an enterprise edition are out of scope.

## Responsible use

Use it **only** on systems you own or have written authorization to test. In bug bounty programs, follow the program's rules and limits. Do not use it against third parties, do not test production without approval, and do not collect real secrets or data. The tool is designed to make out-of-scope use harder, but responsibility lies with whoever operates it. See [`SECURITY.md`](SECURITY.md).

## Documentation

| Document | Contents |
|---|---|
| [`docs/en/installation.md`](docs/en/installation.md) | Installation: published image, local image or source code |
| [`docs/en/usage.md`](docs/en/usage.md) | Usage guide: lab, Recorder, real targets, triage, reports and API examples |
| [`docs/operations.md`](docs/operations.md) | Operations: token, data, backup, restore, upgrade and common problems |
| [`docs/capability-matrix.md`](docs/capability-matrix.md) | What each channel runs today |
| [`docs/SPEC.md`](docs/SPEC.md) | Product and engineering specification |
| [`docs/architecture.md`](docs/architecture.md) | Architecture |
| [`docs/en/threat-model.md`](docs/en/threat-model.md) | Threat model of the tool itself |
| [`docs/security-review.md`](docs/security-review.md) | Security review of isolation and egress (M7) |
| [`docs/adr/`](docs/adr/README.md) | Architecture decisions (ADR-0001 to ADR-0041) |
| [`docs/releasing.md`](docs/releasing.md) | Release process |
| [`docs/progress.md`](docs/progress.md) | Actual status, evidence and resume point |
| [`ROADMAP.md`](ROADMAP.md) and [`CHANGELOG.md`](CHANGELOG.md) | Backlog and changes |
| [`schemas/`](schemas/) | JSON Schemas of the contracts |

## Contributing

Contributions are welcome. Read [`CONTRIBUTING.md`](CONTRIBUTING.md) and the [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md). Report vulnerabilities as described in [`SECURITY.md`](SECURITY.md), not in public issues.

## License

[Apache-2.0](LICENSE). Third-party components keep their own licenses.
