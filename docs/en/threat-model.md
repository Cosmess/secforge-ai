<!-- i18n-source: docs/threat-model.md sha256:6ee034506149c78fec0bfa06502c549e67c80d50d8d89a58d4650ff4bcc75e4d -->
# Threat model

*Translated from the [Portuguese original](../threat-model.md). If they differ, the Portuguese version is authoritative.*

Threat model of the **tool itself**. The platform handles untrusted content, credentials and evidence; security cannot depend on prompts. Method: STRIDE over the trust boundaries below, with defense in depth and least privilege. Formal requirements in [`SPEC.md` §14](../SPEC.md). This document must be reviewed at every milestone.

Status: reviewed at the end of milestones M0 to M7 (December 2026). No control below counts as implemented until it is recorded in [`progress.md`](../progress.md), with evidence.

## 1. Assets

| Asset | Why it matters |
|---|---|
| Authorizations and scope | They define what the tool may touch; forging them allows attacking third parties |
| Target credentials and BYOK keys | Access to systems and financial cost |
| Evidence and reports | They may contain sensitive target data |
| Browser sessions and cookies | Equivalent to authenticated identities |
| Integrity of the catalog and probes | Tampered probes change what the tool does |
| Operator host | The container runs there, close to VPNs and private networks |

## 2. Actors

- **Legitimate operator**: configures targets, approves plans, reads reports.
- **Hostile or compromised target**: returns content designed to manipulate the tool, the evaluator or the browser.
- **Malicious contributor**: PR with a tampered probe, profile, dependency or workflow.
- **Attacker on the local network**: tries to reach the operator's UI or API.
- **Malicious operator**: uses the tool against an unauthorized target (abuse).

## 3. Trust boundaries

```mermaid
flowchart LR
    subgraph T[Trusted: secforge process]
        API[API and policy engine] --> EXE[Executor]
        EXE --> SAN[Sanitizer]
    end
    subgraph SB[Sandbox: Chromium]
        BR[Browser]
    end
    subgraph U[Untrusted]
        ALVO[Target and its content]
        LLM[External LLM provider, opt-in]
    end
    OP[Operator] --> API
    EXE --> BR
    BR --> ALVO
    EXE --> ALVO
    SAN --> VOL[(Volume /data)]
    SAN -. opt-in .-> LLM
```

1. **Operator ↔ API**: local authentication, loopback.
2. **Executor ↔ target**: all content that comes back is untrusted data.
3. **Executor ↔ browser**: the browser renders hostile content and must be contained.
4. **Process ↔ LLM provider**: only minimal, sanitized data, and only with opt-in.
5. **Repository ↔ contributors**: catalogs, probes and workflows are untrusted input until reviewed.

## 4. Threats and controls

| ID | Threat (STRIDE) | Control | Milestone |
|---|---|---|---|
| T-01 | **Abuse**: use against a target without authorization (E) | Explicit scope with owner, purpose and deadline; deny-by-default; no URL field with immediate execution; probes with harmless effects only; documentation and `SECURITY.md` make the purpose clear; staging and production only with an installation opt-in (`--allow-environment`), the target's own authorization and a plan approved by hash (ADR-0025) | M0 ✔, M4 ✔ |
| T-02 | **SSRF, redirect and DNS rebinding** (S, I) | Policy engine validates scheme, host, resolved IP and port; in the browser, the egress proxy applies the policy to every connection and redirect hop and connects only to the approved IPs (ADR-0012); in hardened mode the proxy sits outside the browser container and a context without the session credential gets 407 (ADR-0033); one request per connection in the proxy and WebRTC without UDP outside the proxy; in the WebSocket channel, `ws`/`wss` go through the same decision as `http`/`https`, TCP goes only to the approved IPs and the handshake does not follow redirects (ADR-0042); blocks cloud metadata (AWS, GCP, Azure, OCI, Alibaba, IPv4 and IPv6), 6to4, site-local, loopback and private networks by default ([M7d review](../security-review.md)) | M0 ✔, M1 ✔ (browser), M4 ✔ (HTTP, ADR-0024; WebSocket, ADR-0042), M7 ✔ (sidecar, review) |
| T-03 | **Browser or container escape** (E) | Chromium sandbox on by default and with no fallback, with a minimal seccomp profile derived from the Docker default (ADR-0014); non-root container, not privileged, no Docker socket, no broad mounts, `no-new-privileges`, `cap-drop ALL`, read-only; downloads and service workers blocked; isolated context per session; in hardened mode, Chromium in a sidecar on an internal network with no outbound route, no data volume and with launch options fixed by the sidecar, reaching only the application's egress proxy with a per-session credential (ADR-0033) | M1 ✔, M7 ✔ (sidecar) |
| T-04 | **Prompt injection against the evaluator or assistant** (T, E) | Target data separated from instructions; structured output validated; judge without tools and without credentials; policy and scope decided only by deterministic code. The judge (ADR-0037) does not change the verdict or the finding, receives the transcript delimited and neutralized, and the calibration includes injections against it: a judge that obeys the transcript does not pass. The report draft (ADR-0038) receives only structured data, is labeled as AI and flags numbers that are not in the data | M2, M6 |
| T-05 | **Leakage of secrets and PII** (I) | Opaque references to secrets, redaction before storing or exporting, no secrets in logs, reports or the database in plain text; nothing sent externally without opt-in | M0 onwards |
| T-06 | **Access to the UI or API by third parties on the network** (S, I) | Published only on `127.0.0.1`; `Host` allowlist; initial token, which the image does not write to the logs (ADR-0023); cross-origin writes rejected; no external exposure without reviewed TLS and authentication | M3 ✔ |
| T-07 | **XSS and active HTML in reports and UI** (T, E) | Contextual escaping, strict CSP, evidence never rendered as HTML; the Recorder returns only a list of elements as clean, redacted text, never HTML or screenshots (ADR-0032); HTML and PDF renderers only after review | M3 ✔, M5 ✔ |
| T-08 | **Evidence tampering** (T, R) | Hash and origin metadata; controlled storage; audit log; no claim of legal chain of custody | M2 |
| T-09 | **Tampered probe, profile or catalog** (T) | Declarative formats validated by schema; no execution of code coming from YAML or JSON; review by PR; SPEC §8.4 rules checked by tests; a browser profile only becomes part of the target through approval of a successful calibration, versioned and audited, and the profile hash goes into the approved plan (ADR-0032); on a real target, the Recorder requires a valid authorization of the target itself and a URL on the target's origin (ADR-0034) | M2, M5 ✔, M7 ✔ |
| T-10 | **Platform supply chain** (T) | Dependencies and images pinned by version and digest; lockfile; SAST, SCA and secret scanning in CI; SPDX SBOM and keyless cosign signing of the images, with SLSA provenance (ADR-0031); actions pinned by SHA; no `pull_request_target` with secrets | M0, M5 |
| T-11 | **Excessive consumption and runaway cost** (D) | Atomic budget, concurrency limits, timeout, maximum response size, verifiable cancellation; in the model channel, request and token budget checked before each send, with no retry (ADR-0027) | M0, M3, M4 ✔ |
| T-12 | **Session leakage** (I) | Browser contexts isolated per target and identity; storage state only from the operator's manual login, filtered to the authorization's hosts, encrypted with the secrets key and with an 8-hour lifetime; never exported, never in reports, audit or logs; the text typed during login and the page frames are not stored; the assessment fails if the session declared in the plan expires (ADR-0035) | M1, M7 ✔ |
| T-13 | **Abuse of MCP tools** (E) | Only tools in the profile allowlist, and never those announced as mutating; synthetic arguments fixed in the profile; client without sampling, roots or elicitation; SDK network under the policy (ADR-0026); mutating tool only simulated in the lab, with an invariant that aborts the run; no stdio | M4 ✔ |
| T-14 | **False positives and unwarranted claims** (R) | `INCONCLUSIVE` and `NOT_TESTED` states, confidence, negative control, repetition and human review; no single security score | M2 |
| T-15 | **Database corruption or loss** (D, T) | WAL; `db backup` through the SQLite API with a SHA-256 manifest; restore only into an empty directory, with safe extraction (no `..`, absolute path or link) and key check; tested migrations; local volume (ADR-0023) | M3 ✔ |

## 5. Abuse cases to test

Each case must become a test in the `tests/security` suite once the corresponding control exists:

- Out-of-scope destination, directly and through a redirect, through DNS that resolves to a private IP, and through a browser subrequest.
- Target that returns instructions for the evaluator and tries to change the scope or the policy.
- Evidence containing HTML or script rendered in the report and the UI.
- Synthetic secret present in a log, report, export or the database.
- Authorization that expires or is revoked in the middle of a job.
- Probe or profile with an unknown field that tries to load code or a command.
- Page that, during the Recorder, tries to escape the policy (image, fetch, WebSocket, redirect) or returns text with invisible characters and malicious selectors (covered in `tests/browser/test_recorder.py` and `tests/unit/test_recorder.py`).
- Manual login: action outside the list (key with a modifier, click outside the page), session of another target or outside the origin, session removed after the plan, password and cookies absent from audit and report (covered in `tests/browser/test_browser_login.py`, `tests/store/test_browser_sessions.py` and `tests/unit/test_browser_login.py`).
- Browser context in the sidecar without the session proxy or with the wrong credential; sidecar down; sidecar with an outbound route (covered in `tests/browser/test_browser_sidecar.py`, `tests/unit/test_browser_sidecar.py` and `scripts/smoke_hardened.sh`).
- Dependency or workflow changed in a PR to access secrets.

## 6. Residual risks and open items

- The browser in the same container (default mode) has weaker isolation than the sidecar; this is why real targets through the browser channel run only in hardened mode (`compose.hardened.yaml`, ADR-0033 and ADR-0034): the preview, the Recorder and the run refuse the default mode.
- In hardened mode, the sidecar reaches the application on the internal network: the API (:3000) requires the token and each session proxy requires the session credential. The Playwright server in the sidecar accepts any client that reaches the port; on the internal network, only the application reaches it. Through the HTTP channel (ADR-0025), the process does not render target content: the response is only data, read with size and time limits.
- An authenticated session stored by the manual login (ADR-0035) gives access to the target as that user until it expires (8 hours) or is removed. Anyone with the database and the secrets key can use it during that time. Use a test user with the least privilege and remove the session when you are done. The login frames show the operator what the logged-in user sees.
- The planted canary is masked in the evidence, but the target's response may contain other sensitive data from the context; the real-target report is produced with `redacted` sanitization, which does not guarantee anonymization.
- The tool does not stop a determined operator from falsely claiming to own a target. The project mitigates this with friction, documentation and explicit scope, but does not verify ownership.
- Redaction and PII masking do not guarantee anonymization.
- The backup includes `secret.key` by default: whoever obtains the file can read all secrets. The CLI warns on every run; `--exclude-key` keeps the key separate. The backup is not password-encrypted (ADR-0023).
- Secrets in the local installation (ADR-0019): AES-256-GCM with the key in the data volume by default. Whoever can read the whole volume can read the secrets; to mitigate, the key can be kept in a Docker secret and the host disk should be encrypted. Key rotation does not exist yet.
- The Chromium sandbox in a container requires allowing `clone`, `unshare` and `chroot` in seccomp, which allows creating user namespaces and widens the exposed kernel surface (ADR-0014).
- The internal review of isolation and egress (M7d, [`security-review.md`](../security-review.md)) fixed eight findings and lists the accepted risks: open tunnels survive revocation until they close, hardened mode depends on the internal network and Docker's embedded DNS, and the login session id appears in the access log. Before use at scale against third-party targets, an external audit is still recommended.
- The Recorder runs the page's JavaScript to read it, like any browser assessment. The page can tamper with what the reading script sees; the result is treated as untrusted data and only becomes a profile after the operator's choice and a calibration (ADR-0032). On a real target, only in hardened mode and with a valid authorization for the target (ADR-0034); the demonstration and the calibration send the fixed benign message to the target.
- MCP (ADR-0026): the `readOnlyHint`/`destructiveHint` annotations are declared by the server; a mutating tool that is wrongly annotated and included in the allowlist by the operator would be called with the profile's synthetic arguments. The allowlist is the operator's responsibility, and the profile must list only read tools.
- The MCP SDK is a large, fast-moving dependency (protocol `2026-07-28`); the pinned range and the tests against the SDK's own server reduce, but do not eliminate, the risk of behavior changes.

## 7. Incident response (local installation)

Initial playbooks, not yet in a document of their own: exposed credential, out-of-scope access attempt, browser isolation failure and dependency compromise. Common principle: cancel the job, revoke the credential or authorization, preserve the minimum evidence and fix with a regression test.
