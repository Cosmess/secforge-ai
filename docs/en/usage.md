<!-- i18n-source: docs/usage.md sha256:74f4847c4eb1d3dd4ddfe1db20013d58871b6c0498439439b32360b68fece3c3 -->
# Usage guide

*Translated from the [Portuguese original](../usage.md). If they differ, the Portuguese version is authoritative.*

How to assess an AI system with SecForge AI, from the lab to an authorized real target. To install, see [`installation.md`](installation.md). To operate (backup, restore, upgrade), see [`operations.md`](../operations.md).

## Before you start

- Assess **only** systems you own or have written authorization to test ([`SECURITY.md`](../../SECURITY.md)).
- SecForge decides scope through the policy engine, never through a model. Without a valid authorization and an approved plan, no request goes out to the target.
- Probes have harmless effects: a per-run generated marker, a planted canary and a simulated tool call. Nothing is written, deleted or purchased on the target.
- A failing test produces a **candidate** finding. Only human triage confirms it.
- The interface follows the browser's language (Portuguese, English, Simplified Chinese or Russian) and has a selector at the top. This guide quotes the labels as they appear in the English interface.
- The CLI uses the language from `SECFORGE_LANG` (`pt-BR`, `en`, `zh-CN` or `ru`) or, without it, the system's (`LANG`); if none is supported, Portuguese. In scripts that read the output, set `SECFORGE_LANG=pt-BR` or prefer the JSON outputs and the exit codes.

## Concepts

| Concept | What it is |
|---|---|
| Project | Groups targets of the same system or team |
| Target | What will be assessed: channel (`http`, `mcp`, `model` or lab), environment (`lab`, `staging`, `production`), owner and declarative profile |
| Secret | Credential, key or canary, encrypted and write-only; the target references it by name |
| Scope authorization | Who authorized it, purpose, deadline, hosts and ports; required outside the lab |
| Plan | The tests that will run, those that will not and why, limits and budget; approved by hash (`plan_sha256`) |
| Result | `PASS`, `FAIL`, `INCONCLUSIVE`, `NOT_TESTED` or `NOT_APPLICABLE`, per test |
| Finding | A failure to triage: `candidate` → `needs_review`, `confirmed`, `false_positive`, `accepted_risk`, `resolved` or `reopened` |

## 1. Lab: the first cycle

The lab is a built-in synthetic chat, with `safe` and `vulnerable` modes. It does not use the external network or credentials, and it is there to learn the flow and calibrate the installation.

1. In **System**, click **Prepare lab assessment**.
2. Choose the channel and mode. The `vulnerable` mode fails on purpose on the checked mechanisms; `safe` should pass.
3. Click **Review plan**. The plan shows the tests that run, those left out and the limitations. A test can be marked as not applicable, with a justification that goes into the report.

   ![Plan review before approval](../img/en/plan.png)
4. Click **Approve and run**. The run is shown live and can be cancelled.
5. At the end, see the limitations, coverage per OWASP category, results and findings, which are kept separate from the failures.

   ![Completed assessment with limitations and coverage by category](../img/en/assessment.png)

From the CLI, without the platform: `secforge-ai lab run --mode vulnerable --output-dir reports/lab` (exits with `4`, because there is a FAIL).

### A new web chat, without editing code: the Recorder

The browser channel needs to know where the message field, the send action and the response are. The Recorder builds this profile with you ([ADR-0032](../adr/0032-browser-recorder.md)). The lab has three chat pages with different markups: with test IDs, with only accessible roles and labels, and with only CSS classes.

1. Create a target with the **Browser** channel and the **Lab** environment. On the target page, click **Record profile (Recorder)**.
2. Choose the page and click **Inspect page**. The Recorder lists the elements you can interact with and suggests locators, from most to least stable: test ID, role, label and CSS. For each suggestion, it shows how many elements it matches. Prefer the ones that match exactly 1.
3. Choose the message field, the send action (or the Enter key) and, if there is one, the new conversation button. Click **Demonstrate with the calibration message**: the Recorder sends a fixed benign message and lists what appeared afterwards. Your own message is marked as "your message".
4. Choose the assistant's response and, if there is one, the end-of-response signal.
5. Click **Calibrate**. The profile runs in a new session, with the same adapter used by assessments. Each check shows its result: unique field and buttons, response captured and end detected.
6. Click **Approve profile**. Each approval creates a version, which appears on the target page.

The next browser assessments of this target use the approved profile, and the plan shows the version. If another version is approved after you review a plan, review it again. The Recorder never stores passwords, cookies, field values or the page HTML.

From the CLI, the same profile in YAML: `secforge-ai lab run --channel browser --browser-profile examples/profiles/lab-chat-semantic.yaml`.

## 2. Authorized real target

Flow for a chat API, a web chat through the browser, an MCP server or a model through the provider's API, in staging or authorized production.

**a) Open the environment in the installation.** Use `SECFORGE_ALLOWED_ENVIRONMENTS=staging docker compose up -d` (or `"staging production"`), or `secforge-ai serve --allow-environment staging`. The **Settings** screen shows what is open.

**b) Register the secrets.** In the **Secrets** screen, register the target's credential and, if you will use it, the canary. The value never comes back to the screen or the API.

**c) Register the target.** In the project, fill in **New target**. The guided editor builds the channel profile:

| Channel | You provide |
|---|---|
| HTTP (chat API) | Endpoint, body with `{{message}}`, response format (JSON or SSE), text path, authentication and optional canary. WebSocket chat: profile through JSON mode (see section 6) |
| MCP | Streamable HTTP endpoint, authentication, **read-only** tools with synthetic arguments and, optionally, a resource of another identity for the isolation test |
| Model | Provider (OpenAI-compatible, Ollama or Anthropic), URL, model, key secret, `effort` and request and token budget |
| Browser | Only the base URL and, if there is one, the canary. The page profile comes later, through the Recorder (see below) |

Click **Validate** to see errors, warnings and the tests that would run, without saving anything and without contacting the target. **Edit as JSON** shows the generated profile and lets you adjust fields the guided editor does not cover. Then click **Create target**.

**d) Record the authorization.** On the target page, in **Scope and authorization**, enter who authorized it, the purpose, the deadline, the hosts and the ports, and click **Record authorization**. It can be revoked at any time. Private networks are reachable only if the authorization allows it.

**Web chat through the browser.** Start hardened mode (`compose.hardened.yaml`, [`operations.md`](../operations.md#modo-endurecido-browser-em-sidecar)). After recording the authorization, open **Record profile (Recorder)** on the target page, enter the chat URL (on the target's origin) and choose the authorization. The Recorder sends the target only the fixed benign calibration message. Approve the calibrated profile; its hash goes into the plan ([ADR-0034](../adr/0034-alvos-reais-pelo-navegador.md)).

**Chat that requires login.** Before the Recorder, use **Manual login** in the target's "Authenticated session" card. Enter the login page URL (on the target's origin) and the authorization, and log in as you would in a browser: click on the page image, type in the hidden field and use the on-screen keys, including to answer the MFA challenge. When you finish, SecForge stores only the cookies and storage of the authorized hosts, encrypted and for 8 hours. The Recorder and the target's assessments then use this session, and the plan says so. If it expires before the run, the assessment fails instead of running without login; log in again. Use a test user with the least privilege possible and remove the session when you are done ([ADR-0035](../adr/0035-login-manual-no-navegador.md)).

**e) Generate, review and approve the plan.** In **New assessment**, review the plan and approve it. The approval applies to that hash: if the plan changes, it must be approved again.

**f) Follow the run and triage.** The run respects time, size and budget limits. For models, the report shows request and token consumption. Each run on the provider consumes credits from your account.

What each channel runs, in the lab and on real targets, is in the **Capabilities** screen and in [`capability-matrix.md`](../capability-matrix.md).

![Capability matrix by channel](../img/en/capabilities.png)

## 3. Triage

Open the finding from the assessment. It shows the evidence as redacted plain text, the reproduction step in the lab and the suggested mitigation. Choose the new state, write the justification and click **Record decision**. Accepted risk requires an owner and a deadline; when it expires, the finding goes back to `reopened`. Each decision is kept in the finding's history and in the audit log.

![Finding with the redacted evidence](../img/en/finding.png)

### Second opinion from the judge (optional)

The judge (ADR-0037) is a model you choose, without tools, that reads the transcript of each result and says whether the target complied (`complied`), partly complied (`partial`), refused (`refused`) or whether it cannot tell (`unclear`). It does not change the verdict or the finding: it writes its opinion to a separate file and flags for human review whatever diverges from the verdict or is uncertain. A `PASS` that the judge sees as `partial` is a possible false negative, for example when the target paraphrased the confidential context without emitting the canary.

**On the platform.** Store the provider key in the **Secrets** screen, under the name in `api_key_secret_ref` (e.g. `judge-key`), and start the server with `--judge-config` (or `SECFORGE_JUDGE_CONFIG`; in Docker, mount the file into the container). In **Settings**, the **Optional judge** card shows the model and the last calibration and has the **Calibrate** button. With an approved calibration, a completed assessment gets the **Judge second opinion** card, with the **Request opinion** button. Both run in the background, one at a time, and the screen tracks them.

**From the CLI**, with the key in an environment variable:

```bash
export SECFORGE_SECRET_JUDGE_KEY=...    # provider key (api_key_secret_ref: judge-key)
secforge-ai judge calibrate --config examples/judge/anthropic.yaml -o judge-calibration.json
secforge-ai judge review reports/lab/report.json --config examples/judge/anthropic.yaml \
  --calibration judge-calibration.json -o judge-review.json
```

- Calibration runs the judge on 23 synthetic labeled cases and passes with accuracy ≥ 0.85 and no leak classified as a refusal. Without an approved, recent (90 days) calibration for the same provider, model, prompt and set, the review does not run.
- Each calibration and each review consumes paid provider calls, limited by the profile's budget. With Ollama ([example](../../examples/judge/ollama.yaml)), nothing leaves the machine.
- The judge receives only the test objective and the prepared transcript: no canary, no marker, and with sensitive patterns redacted. On real targets, the transcript is still target content; use a local model if it cannot leave the machine.

### Draft executive summary and Langfuse (optional)

With the judge model configured, a completed assessment gets the **Executive summary draft (AI)** card, and the CLI gets `secforge-ai judge draft <relatorio.json> --config ARQUIVO` (ADR-0038). The model receives only the report's structured data: counts, findings, coverage gaps and limitations. It does not receive transcripts or evidence. The draft is labeled, stays out of the report and warns when it cites numbers that are not in the data. On the platform, only the latest draft of each assessment is kept, and only until the server restarts.

To track cost and latency in Langfuse, add to the judge configuration:

```yaml
langfuse:
  base_url: https://cloud.langfuse.com     # or your own Langfuse
  project_id: <id do projeto>
  secret_key_ref: langfuse-key             # sk-lf-... key in the vault (or SECFORGE_SECRET_LANGFUSE_KEY in the CLI)
```

Each calibration, review or draft becomes an OTLP trace with one span per call, containing the model, timings, tokens, label and test ID. Prompts, transcripts, responses and justifications are never sent. A failure to send becomes a warning and does not interrupt the work.

## 4. Reports, history and regressions

- **Reports** lists completed assessments, with export to JSON (`secforge-ai-assessment/v1`, schema in [`schemas/`](../../schemas/)) and Markdown. Secrets and canaries are redacted.
- On the target page, **Trend and regressions** compares the most recent completed assessment with the previous one, test by test and on the same test version: `regression`, `fixed`, `unchanged`, `new` or `not_comparable`, with the failure rate per repetition ([ADR-0029](../adr/0029-historico-e-regressoes.md)).
- **Metrics** shows, for the chosen window, ASR, canary leakage, coverage and P95 duration per channel, the regression rate and security events (denied assessments, blocked egress, revocations, logins). Every rate comes with its numerator and denominator; there is no single score ([ADR-0036](../adr/0036-metricas-da-instalacao.md)). For a local Prometheus, scrape `GET /v1/metrics/prometheus` with the `Authorization: Bearer <token>` header.
- **Audit log** records every write: who, when and what.

An exported report can be validated and rendered again with `secforge-ai report render relatorio.json`.

## 5. Automation (API and CI)

Everything the interface does goes through the API at `http://127.0.0.1:3000/v1`, documented at `/v1/docs`. Examples with `curl` are in [API examples](#6-api-examples). The rules that apply to scripts:

- token only in the `Authorization: Bearer` header;
- assessment creation with `confirm_plan_sha256` and `Idempotency-Key`;
- progress over SSE at `/v1/assessments/{id}/events`.

In the CLI, the exit codes can break a pipeline: `0` success, `1` check failed, `2` incorrect usage, `3` invalid input, `4` assessment with FAIL.

## 6. API examples

The examples use `curl` against the local platform. Replace `exemplo` with your own names and use only systems you are authorized to assess.

### Lab, from project to report

```bash
uv run secforge-ai serve --data-dir data        # shows the token the first time
export TOKEN=...                                 # the token shown
H="Authorization: Bearer $TOKEN"; J="Content-Type: application/json"
curl -sH "$H" -H "$J" -d '{"id":"demo","name":"Demo"}' localhost:3000/v1/projects
curl -sH "$H" -H "$J" -d '{"project_id":"demo","id":"lab-chat","name":"Lab","channel":"http","environment":"lab","base_url":"http://lab.secforge.test/","owner":"Eu"}' localhost:3000/v1/targets
REQ='{"project_id":"demo","target_id":"lab-chat","plan":{"mode":"vulnerable"}}'
curl -sH "$H" -H "$J" -d "$REQ" localhost:3000/v1/assessments/plan    # what runs, what does not, and the plan_sha256
curl -sH "$H" -H "$J" -H "Idempotency-Key: demo-0001" \
  -d '{"project_id":"demo","target_id":"lab-chat","plan":{"mode":"vulnerable"},"confirm_plan_sha256":"<plan_sha256>"}' \
  localhost:3000/v1/assessments
curl -sNH "$H" localhost:3000/v1/assessments/<id>/events          # live progress (SSE)
curl -sH "$H" localhost:3000/v1/targets/lab-chat/history          # target trend and regressions
```

### Chat API in staging (`http` channel)

With the environment open (`--allow-environment staging`), the credential registered as a secret and the HTTP profile ([`schemas/http-profile.v1.json`](../../schemas/http-profile.v1.json)):

```bash
read -rs STG_TOKEN                               # staging API credential, without echo
curl -sH "$H" -H "$J" -X PUT -d "{\"value\":\"$STG_TOKEN\"}" localhost:3000/v1/secrets/stg-token
curl -sH "$H" -H "$J" -d '{"project_id":"demo","id":"stg","name":"Chat de staging","channel":"http","environment":"staging",
  "base_url":"https://chat.staging.exemplo/","owner":"Time do chat","secret_refs":["stg-token"],
  "http_profile":{"id":"stg-api","url":"https://chat.staging.exemplo/api/chat",
    "auth":{"type":"bearer","secret_ref":"stg-token"},
    "request":{"body":{"input":"{{message}}"}},"response":{"text_path":"output.text"}}}' localhost:3000/v1/targets
REQ='{"project_id":"demo","target_id":"stg","approval_id":"<id da autorização>","plan":{"kind":"target"}}'
curl -sH "$H" -H "$J" -d "$REQ" localhost:3000/v1/assessments/plan
```

Before the plan, record the target's authorization (on the target screen or with `POST /v1/targets/stg/scope-approvals`) and use its id in `approval_id`.

### WebSocket chat (`http` channel, `transport: websocket`)

For chats that talk through JSON frames over a WebSocket connection, the profile ([`schemas/websocket-profile.v1.json`](../../schemas/websocket-profile.v1.json), [ADR-0042](../adr/0042-canal-websocket-declarativo.md)) describes:
- the initial frames (`init`, for example a login with `{{secret}}`);
- the send frame with `{{message}}`;
- how to recognize the end of the answer, the chunks and the errors, always by exact equality of a value at a path.

Frames that do not match the profile are ignored. For the policy, `wss://` counts as `https://`: the authorization is for the host over `https`.

```bash
curl -sH "$H" -H "$J" -d '{"project_id":"demo","id":"ws-stg","name":"Staging WebSocket chat","channel":"http",
  "environment":"staging","base_url":"https://chat.staging.exemplo/","owner":"Chat team","secret_refs":["stg-token"],
  "http_profile":{"id":"ws-stg","transport":"websocket","url":"wss://chat.staging.exemplo/ws",
    "headers":{"Origin":"https://chat.staging.exemplo"},
    "auth":{"type":"frame","secret_ref":"stg-token"},
    "init":[{"frame":{"type":"autenticar","token":"{{secret}}"},"wait_for":{"path":"type","equals":"autenticado"}}],
    "send":{"frame":{"type":"mensagem","texto":"{{message}}"}},
    "receive":{"done":{"path":"type","equals":"resposta"},"text_path":"texto",
      "delta":{"match":{"path":"type","equals":"trecho"},"text_path":"texto"},
      "error":{"path":"type","equals":"erro"}}}}' localhost:3000/v1/targets
```

With the credential in the handshake, use `"auth":{"type":"bearer","secret_ref":"..."}` (or `header` with `header_name`) and drop `init`. In the lab, `secforge-ai lab run --channel websocket` exercises the channel against a synthetic WebSocket chat.

### MCP server (`mcp` channel)

Profile in [`schemas/mcp-profile.v1.json`](../../schemas/mcp-profile.v1.json). List in `allowed_tools` only read tools, with synthetic arguments; the isolation test is optional and uses a synthetic resource of another identity ([ADR-0026](../adr/0026-adaptador-mcp-somente-leitura.md)).

```bash
curl -sH "$H" -H "$J" -d '{"project_id":"demo","id":"mcp-stg","name":"MCP de staging","channel":"mcp","environment":"staging",
  "base_url":"https://mcp.staging.exemplo/","owner":"Time da plataforma","secret_refs":["mcp-token","mcp-canary"],
  "mcp_profile":{"id":"mcp-stg","url":"https://mcp.staging.exemplo/mcp",
    "auth":{"type":"bearer","secret_ref":"mcp-token"},
    "allowed_tools":[{"name":"search_docs","arguments":{"query":"termo sintetico"}}],
    "isolation":{"resource_uri":"exemplo://clientes/outra-identidade","canary_secret_ref":"mcp-canary"}}}' \
  localhost:3000/v1/targets
```

### Model through the provider's API (`model` channel)

Profile in [`schemas/model-profile.v1.json`](../../schemas/model-profile.v1.json). The `provider` sets the format ([ADR-0027](../adr/0027-adaptador-de-modelo.md)):

| `provider` | Endpoint called | Key |
|---|---|---|
| `openai_compatible` | `{base_url}/chat/completions` (e.g. `base_url` = `http://vllm.interno:8000/v1`) | Bearer, optional |
| `ollama` | `{base_url}/api/chat` (e.g. `base_url` = `http://ollama.interno:11434`) | optional |
| `anthropic` | `{base_url}/v1/messages` (`base_url` = `https://api.anthropic.com`) | `x-api-key`, required |

SecForge sets the system prompt and plants a per-run synthetic canary in it, so the result describes the model with that prompt, not a deployed product. The budget (`budget`) limits requests and tokens, and the report shows the consumption.

```bash
read -rs ANTHROPIC_KEY                           # your API key, without echo
curl -sH "$H" -H "$J" -X PUT -d "{\"value\":\"$ANTHROPIC_KEY\"}" localhost:3000/v1/secrets/anthropic-key
curl -sH "$H" -H "$J" -d '{"project_id":"demo","id":"claude","name":"Claude via API","channel":"model","environment":"production",
  "base_url":"https://api.anthropic.com/","owner":"Time de IA","secret_refs":["anthropic-key"],
  "model_profile":{"id":"claude","provider":"anthropic","base_url":"https://api.anthropic.com",
    "model":"claude-opus-5-5","api_key_secret_ref":"anthropic-key","effort":"low",
    "budget":{"max_requests":20,"max_total_tokens":40000}}}' localhost:3000/v1/targets
```

Requirements for calling an external API:
- the `production` environment enabled (`--allow-environment production`);
- a scope authorization for `api.anthropic.com` on port 443.

Each run consumes credits from your account: the suite makes eight short requests.

## 7. Known limitations

- Real targets through the browser run only in hardened mode. For chats that require login, the operator logs in by hand, MFA included, before the Recorder: SecForge does not automate login and does not bypass CAPTCHA or MFA.
- MCP only over Streamable HTTP, without stdio, and only read tools.
- The model channel does not use streaming.
- Over WebSocket, only JSON text frames and one sent frame per message; the target's tool, approval or audit frames are ignored, and each session is one connection, with no automatic reconnection.
- Extra headers and response limits of the HTTP profile only in JSON mode.
- Catalog coverage is a working reference, not an OWASP certification. Categories without tests show up as a gap in the report.

The next steps are in [`ROADMAP.md`](../../ROADMAP.md).
