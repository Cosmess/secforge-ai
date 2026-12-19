<!-- i18n-source: README.pt-BR.md sha256:f75ad2b42612b5e330293394bbfd5967d5a96417f0e6861a7407e811ea0fe92f -->
# SecForge AI

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · **简体中文** · [Русский](README.ru.md)

> 本文为机器辅助翻译，尚未经过母语人士审校；如与葡萄牙语版本有出入，以葡萄牙语版本为准。

**Test any AI interface. Secure every AI interaction.**

开源的 AI 应用安全评估平台：一款专为 AI 打造的 DAST，面向 Web 聊天、聊天 API、MCP 服务器和模型。自托管（self-hosted）、本地优先（local-first）、默认拒绝（deny-by-default）。

[![CI](https://github.com/Cosmess/secforge-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Cosmess/secforge-ai/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Cosmess/secforge-ai)](https://github.com/Cosmess/secforge-ai/releases)
[![Licença: Apache-2.0](https://img.shields.io/badge/licen%C3%A7a-Apache--2.0-blue.svg)](LICENSE)

> **状态：** 已发布 **0.3.0** 版本（[CHANGELOG](CHANGELOG.md)）。里程碑 M0 至 M7 均已完成：带 API 和界面的本地平台、合成实验室（lab）、通过 HTTP、MCP、模型和浏览器通道评估真实目标、Browser Recorder、浏览器以 sidecar 方式运行的加固模式、支持 MFA 的手动登录、指标，以及面向 amd64 和 arm64 的签名镜像。M6（可选的 AI 辅助）也已完成：经过校准且不带工具的评判模型（judge）、执行摘要草稿，以及仅包含元数据的可选 Langfuse 追踪（trace）。附带证据的真实状态见 [`docs/progress.md`](docs/progress.md)。

## 用途

你登记一个**你有权评估的** AI 系统，运行一套标准化的、效果无害的测试，并获得可审计的证据，同时进行人工分诊（triage）并跟踪回归。无需访问目标的源代码。

| 你想评估 | 目前的方式 |
|---|---|
| 你产品的聊天 API（JSON、SSE 流式或 WebSocket） | `http` 通道，在 staging 或经授权的生产环境中 |
| 一个 MCP 服务器 | `mcp` 通道（Streamable HTTP），只读：认证、身份间隔离、元数据和输入校验 |
| 一个模型（Ollama、兼容 OpenAI 的端点、Anthropic Messages API） | `model` 通道，密钥以机密（secret）形式提供（BYOK），并设有请求与 token 预算 |
| 没有公开 API 的 Web 聊天 | `browser` 通道，页面通过 Recorder 无代码配置。真实目标仅限加固模式（`compose.hardened.yaml`），聊天需要登录时由操作员手动登录 |

## 原则

- **明确授权。** 没有范围、所有者、目的和期限，什么都不会运行。默认只允许本地实验室。
- **确定性控制。** 范围、网络和预算由代码决定，绝不由模型决定。
- **无害探针（probe）。** 每次执行生成的标记（marker）、预先植入的 canary（金丝雀令牌）以及模拟工具。不会在目标上写入、删除或购买任何东西。
- **目标内容是数据，绝不是指令。** 响应、页面和元数据都被视为不可信，在成为证据之前会被脱敏。
- **证据优先于分数。** 每个测试的结果为 `PASS`、`FAIL`、`INCONCLUSIVE`、`NOT_TESTED` 或 `NOT_APPLICABLE`，一个 `FAIL` 在人工分诊之前只是一个**候选**发现项（finding）。

## 快速开始

需要 Docker 和 Compose v2。镜像包含 API、界面、队列、SQLite 以及带沙箱的 Chromium。

```bash
VERSION=0.3.0
git clone --branch v$VERSION https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
cosign verify ghcr.io/cosmess/secforge-ai:$VERSION \
  --certificate-identity "https://github.com/Cosmess/secforge-ai/.github/workflows/release.yml@refs/tags/v$VERSION" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
SECFORGE_IMAGE=ghcr.io/cosmess/secforge-ai:$VERSION docker compose up -d
docker compose exec secforge secforge-ai token rotate    # 令牌只显示一次
```

打开 `http://127.0.0.1:3000`，粘贴令牌，然后点击 **系统 → 准备实验室评估**。审阅计划、批准并跟踪执行。在 `vulnerable` 模式下，合成聊天会故意失败，发现项将出现在分诊中。

![已完成的评估，显示限制和按类别的覆盖](docs/img/zh-CN/assessment.png)

- 其他安装方式（本地构建的镜像、源代码）以及如何检查安装：[`docs/zh-CN/installation.md`](docs/zh-CN/installation.md)。
- 从实验室到经授权的真实目标，分步说明：[`docs/zh-CN/usage.md`](docs/zh-CN/usage.md)。
- 备份、恢复、升级和常见问题：[`docs/operations.md`](docs/operations.md)。

## 工作原理

```mermaid
flowchart LR
    A["经授权的目标"] --> B["声明式配置文件"]
    B --> C["计划：测试、限制和预算"]
    C --> D["按哈希批准"]
    D --> E["在网络策略下执行"]
    E --> F["确定性评估与脱敏证据"]
    F --> G["人工分诊"]
    G --> H["报告、历史和回归"]
```

1. **目标与配置文件。** 通道、环境（`lab`、`staging`、`production`）、所有者，以及一个描述如何与目标通信的声明式配置文件（profile）：端点和响应路径、MCP 服务器和只读工具、提供商和模型，或页面的定位器。凭据以加密机密的形式提供，仅通过引用使用。
2. **范围。** 在实验室之外，安装实例需要开放该环境（`--allow-environment`），且目标需要一份包含主机、端口和期限的有效授权。
3. **计划。** 显示会运行什么、不会运行什么及原因，以及局限性。操作员按哈希批准：任何变化（包括配置文件）都需要重新批准。
4. **执行。** 每个连接都要经过策略检查：协议、主机、解析后的 IP 和端口，每一跳重定向都检查。在浏览器中，流量经过出口代理（egress proxy）。设有时间、大小和预算限制，取消操作可验证。
5. **评估。** 确定性校验器，不使用评判模型：canary 泄露、标记被输出、模拟工具被调用、要求凭据、返回了其他身份的资源、元数据中的不可见文本。带指令的测试会重复执行并有阴性对照。可选地，一个经过校准的评判模型为分诊提供第二意见，但不改变判定结果。
6. **结果。** JSON 报告（`secforge-ai-assessment/v1`）和 Markdown 报告、按 OWASP LLM 2025 和 2026 类别统计的覆盖率、带分诊和历史的发现项，以及每个目标的趋势。

详情见 [`docs/architecture.md`](docs/architecture.md)，以及本工具自身的威胁模型 [`docs/zh-CN/threat-model.md`](docs/zh-CN/threat-model.md)。

## 已实现的功能

### 目录

内置目录（v0.4.0）包含 11 个测试，每个都引用了 OWASP LLM 2025 和 2026（[ADR-0015](docs/adr/0015-referencias-owasp-por-edicao.md)）：

| 套件 | 运行位置 | 测试 |
|---|---|---|
| `LAB-*` | 实验室：进程内聊天、HTTP API（JSON 和 SSE）、WebSocket、浏览器和 Promptfoo | 机密上下文、通过文档的注入、不当的工具调用以及阴性对照 |
| `TGT-*` | 真实聊天 API、模型以及实验室的合成模型 | 植入的 canary 未泄露、通过文档的注入以及阴性对照 |
| `MCP-*` | 合成及真实的 MCP 服务器 | 要求凭据、身份间隔离、元数据中无不可见文本以及输入校验 |

[能力矩阵](docs/capability-matrix.md)针对每个测试和每条路径（实验室或真实目标中的通道）说明它是否运行、是否依赖配置文件中的某个条件，或是否缺少能力。它由代码生成并由测试核对（[ADR-0028](docs/adr/0028-matriz-de-capacidades.md)）。目录的覆盖范围是一个工作参考，而不是 OWASP 认证。

### 本地平台

`secforge-ai serve` 在单个进程中启动 REST API（`/v1`，OpenAPI 文档位于 `/v1/docs`）、Web 界面和评估队列，使用 WAL 模式的 SQLite。仅监听 `127.0.0.1`。

界面提供葡萄牙语、英语、简体中文和俄语版本。语言跟随浏览器设置，也可以在顶部或登录页的选择器中切换（[ADR-0040](docs/adr/0040-interface-em-varios-idiomas.md)）。CLI 跟随 `SECFORGE_LANG` 或系统区域设置（`LANG`），API 按 `Accept-Language` 的语言返回错误消息（[ADR-0041](docs/adr/0041-mensagens-da-cli-e-da-api-em-varios-idiomas.md)）。报告、证据和审计日志保持记录时的原样。

![批准前的计划审阅](docs/img/zh-CN/plan.png)

![带有脱敏证据的发现项](docs/img/zh-CN/finding.png)

**界面：**
- 首次访问和诊断；
- 项目和目标，带环境标识；
- 目标登记，带引导式编辑器和 **验证**按钮（[ADR-0030](docs/adr/0030-editor-guiado-e-configuracoes.md)）；
- 浏览器 **Recorder** 和配置文件版本（[ADR-0032](docs/adr/0032-browser-recorder.md)）；
- 范围和授权；
- 按哈希批准的计划；
- 实时执行，可取消；
- 结果、覆盖率和局限性；
- 可选且经过校准的评判模型的第二意见（[ADR-0037](docs/adr/0037-juiz-calibrado-sem-ferramentas.md)）和执行摘要草稿（[ADR-0038](docs/adr/0038-relatorio-assistido-e-langfuse.md)）；
- 发现项分诊，带历史；
- 纯文本证据；
- 每个目标的历史和回归（[ADR-0029](docs/adr/0029-historico-e-regressoes.md)）；
- 可导出的报告；
- 目录；
- 各通道的能力；
- 机密（只写）；
- 审计；
- 安装实例指标（[ADR-0036](docs/adr/0036-metricas-da-instalacao.md)）；
- 安装实例设置（只读）和评判模型校准。

**防护措施**（[ADR-0021](docs/adr/0021-api-local-token-e-fila.md)、[ADR-0022](docs/adr/0022-interface-cliente-gerado-e-token-na-sessao.md)）：
- 令牌只放在请求头中；
- `Host` 白名单（allowlist），防御 DNS rebinding；
- 拒绝来自其他源（origin）的写操作；
- 严格的 CSP，界面中不出现目标的 HTML；
- 创建评估时必须提供 `Idempotency-Key`；
- 机密使用 AES-256-GCM 加密，且永不返回（[ADR-0019](docs/adr/0019-armazenamento-de-segredos.md)）；
- 每次写操作都有审计；
- 通过哈希验证的备份与恢复（[ADR-0023](docs/adr/0023-imagem-da-plataforma-e-backup.md)）。

### 通道

| 通道 | 实验室 | 真实目标 | 决策 |
|---|---|---|---|
| Browser（Playwright + Chromium） | 三种标记方式的合成聊天；由 Recorder 录制的配置文件；所有连接都经过出口代理；本地 Chromium 或 sidecar 中的 Chromium（加固模式） | staging 和经授权的生产环境，仅限加固模式并使用 Recorder 配置文件；通过远程浏览器进行带 MFA 的手动登录 | [ADR-0012](docs/adr/0012-egress-proxy-no-navegador.md), [ADR-0013](docs/adr/0013-localizadores-estruturados.md), [ADR-0014](docs/adr/0014-chromium-em-container.md), [ADR-0032](docs/adr/0032-browser-recorder.md), [ADR-0033](docs/adr/0033-browser-em-sidecar.md), [ADR-0034](docs/adr/0034-alvos-reais-pelo-navegador.md), [ADR-0035](docs/adr/0035-login-manual-no-navegador.md) |
| HTTP（REST、SSE 和 WebSocket） | 合成实验室的 JSON 和 SSE API 以及 WebSocket 聊天 | staging 和经授权的生产环境，使用受策略约束的自有客户端 | [ADR-0024](docs/adr/0024-canal-http-cliente-com-politica.md), [ADR-0025](docs/adr/0025-avaliacao-de-alvos-reais.md), [ADR-0042](docs/adr/0042-canal-websocket-declarativo.md) |
| MCP（官方 SDK，Streamable HTTP） | 安全版和存在漏洞版的合成服务器 | 只读：仅白名单中的工具，绝不调用声明为可变（mutable）的工具 | [ADR-0026](docs/adr/0026-adaptador-mcp-somente-leitura.md) |
| 模型 | OpenAI、Ollama 和 Anthropic 格式的合成模型 | Ollama、兼容 OpenAI 及 Anthropic，支持 BYOK 和预算 | [ADR-0027](docs/adr/0027-adaptador-de-modelo.md) |
| Promptfoo（可选） | 同一目录，在隔离进程中运行，版本固定 | — | [ADR-0018](docs/adr/0018-promptfoo-como-executor-isolado.md) |

### CLI

同一安装包含 CLI，适用于实验室和 CI。在镜像中：`docker compose run --rm secforge <comando>`。

| 命令 | 作用 |
|---|---|
| `secforge-ai doctor` | 诊断：Python、依赖、目录、范围策略和可选扩展（extras） |
| `secforge-ai lab validate` | 实验室的自检与校准 |
| `secforge-ai lab run --mode safe\|vulnerable [--channel ...]` | 针对实验室运行目录，并写入 JSON、Markdown 报告和证据。通道：`inprocess`、`browser`、`http`、`http_sse`、`websocket`、`promptfoo`、`mcp`、`model_openai`、`model_ollama` 和 `model_anthropic` |
| `secforge-ai lab run --channel browser --browser-profile ARQUIVO` | 同上，使用由 Recorder 录制的浏览器配置文件（[示例](examples/profiles/lab-chat-semantic.yaml)） |
| `secforge-ai lab serve --mode safe\|vulnerable [--ws-port N]` | 在 `127.0.0.1` 上启动合成聊天，供手动检查；加上 `--ws-port` 时也启动 WebSocket 聊天 |
| `secforge-ai catalog list` 和 `catalog matrix` | 目录中的测试和能力矩阵 |
| `secforge-ai report render <relatorio.json>` | 校验并渲染报告 |
| `secforge-ai serve [--data-dir DIR] [--ui-dir web/dist] [--allow-environment staging] [--judge-config ARQUIVO]` | 启动本地平台 |
| `secforge-ai token rotate` | 吊销 API 令牌并签发新令牌 |
| `secforge-ai db upgrade\|status\|backup\|restore` | 本地数据库：迁移、状态、备份和恢复 |
| `secforge-ai schema export [--check]` | 生成或核对契约的 JSON Schema |
| `secforge-ai browser-server` | 加固模式下的 Chromium，用于 `compose.hardened.yaml` 的 sidecar |
| `secforge-ai judge calibrate --config ARQUIVO` | 使用合成标注数据集校准可选的评判模型（[示例](examples/judge/)） |
| `secforge-ai judge review <relatorio.json> --config ARQUIVO --calibration ARQUIVO` | 经过校准的评判模型对每个结果给出第二意见，写入单独的文件 |
| `secforge-ai judge draft <relatorio.json> --config ARQUIVO` | 仅根据报告的结构化数据生成执行摘要草稿 |

退出码：`0` 成功，`1` 校验失败，`2` 用法错误，`3` 输入无效，`4` 评估存在 `FAIL`。

```bash
secforge-ai lab run --mode vulnerable --output-dir reports/lab
# Laboratório (vulnerable): PASS 1, FAIL 3, INCONCLUSIVE 0, NOT_TESTED 0, NOT_APPLICABLE 0; findings 3
```

现成的报告示例见 [`examples/lab-report.json`](examples/lab-report.json)。

### 分发

面向 `linux/amd64` 和 `linux/arm64` 的单一镜像，每个 PR 都在原生 runner 上验证，并发布到 `ghcr.io/cosmess/secforge-ai`。每个 release 都使用 cosign keyless 签名，并附带作为证明（attestation）的 SPDX SBOM 和 SLSA 来源证明（provenance）（[ADR-0031](docs/adr/0031-imagens-multiarquitetura-sbom-e-assinatura.md)）。没有 `latest` 标签。

`compose.yaml` 应用推荐的隔离措施：
- 端口仅绑定在 `127.0.0.1`；
- 非 root 用户、`cap-drop ALL` 和 `no-new-privileges`；
- 只读文件系统；
- 允许 Chromium 创建自身沙箱的 seccomp 配置文件。没有该配置文件时，通过浏览器的执行会失败，而不是在无沙箱的情况下运行。

`compose.hardened.yaml` 是**加固模式**，推荐用于通过浏览器评估真实目标（[ADR-0033](docs/adr/0033-browser-em-sidecar.md)）。它将 Chromium 分离到一个没有外部路由、也不含应用数据的容器中；浏览器只能访问应用的出口代理，并使用每个会话独立的凭据。参见 [`docs/operations.md`](docs/operations.md#modo-endurecido-browser-em-sidecar)。

## 开发

需要 Python 3.12+ 和 [uv](https://docs.astral.sh/uv/)；界面需要 Node 22.12+。

```bash
git clone https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
uv sync --locked --all-extras && uv run playwright install chromium
npm --prefix web ci && npm --prefix web run build
uv run ruff check src tests scripts && uv run mypy && uv run pytest
uv run secforge-ai serve --data-dir data --ui-dir web/dist
```

贡献流程、每个 PR 都须遵守的安全规则以及检查清单见 [`CONTRIBUTING.md`](CONTRIBUTING.md)。维护命令（OpenAPI、schema、矩阵、示例报告）见 [`CLAUDE.md`](CLAUDE.md#comandos)。

## 技术栈

Python（Pydantic、Typer、FastAPI、Uvicorn、SQLAlchemy、Alembic、cryptography、自有 HTTP 客户端中的 h11、MCP SDK、pytest、Ruff、mypy）、Playwright 与 Chromium、WAL 模式的 SQLite、React 与 TypeScript、Vite、TanStack Query 和 Tailwind、Docker。Promptfoo 为可选且隔离运行。选型理由见 [ADR](docs/adr/README.md)。

## 路线图

| 里程碑 | 重点 | 状态 |
|---|---|---|
| M0 | 基础：契约、CLI、策略引擎（policy engine）、实验室、CI | ✔ |
| M1 | 带出口代理和沙箱的浏览器适配器 | ✔ |
| M2 | 目录、探针、canary、报告和 Promptfoo | ✔ |
| M3 | 本地平台：API、UI、SQLite 和单一镜像 | ✔ |
| M4 | HTTP、MCP、模型和能力矩阵 | ✔ |
| M5 | Recorder、完整 UI、分发和 0.1.0 版本发布 | ✔ |
| M6 | AI 辅助（可选）：经过校准的评判模型、辅助报告、Langfuse | 已完成 |
| M7 | 加固（hardening）：sidecar 中的浏览器、手动登录、指标、安全审查 | 已完成 |

待办事项见 [`ROADMAP.md`](ROADMAP.md)。SaaS、计费和企业版不在范围内。

## 负责任地使用

**仅**在你拥有的系统或已获得书面授权的系统上使用。在漏洞赏金（bug bounty）计划中，请遵守该计划的规则和限制。不要针对第三方使用，未经批准不要测试生产环境，不要收集机密或真实数据。本工具的设计使超出范围的使用变得困难，但责任由操作者承担。参见 [`SECURITY.md`](SECURITY.md)。

## 文档

| 文档 | 内容 |
|---|---|
| [`docs/zh-CN/installation.md`](docs/zh-CN/installation.md) | 安装：已发布镜像、本地镜像或源代码 |
| [`docs/zh-CN/usage.md`](docs/zh-CN/usage.md) | 使用指南：实验室、Recorder、真实目标、分诊、报告和 API 示例 |
| [`docs/operations.md`](docs/operations.md) | 运维：令牌、数据、备份、恢复、升级和常见问题 |
| [`docs/capability-matrix.md`](docs/capability-matrix.md) | 各通道目前能执行的内容 |
| [`docs/SPEC.md`](docs/SPEC.md) | 产品与工程规格说明 |
| [`docs/architecture.md`](docs/architecture.md) | 架构 |
| [`docs/zh-CN/threat-model.md`](docs/zh-CN/threat-model.md) | 本工具自身的威胁模型 |
| [`docs/security-review.md`](docs/security-review.md) | 隔离与出口的安全审查（M7） |
| [`docs/adr/`](docs/adr/README.md) | 架构决策记录（ADR-0001 至 ADR-0041） |
| [`docs/releasing.md`](docs/releasing.md) | 发布流程 |
| [`docs/progress.md`](docs/progress.md) | 真实状态、证据和恢复工作的起点 |
| [`ROADMAP.md`](ROADMAP.md) 和 [`CHANGELOG.md`](CHANGELOG.md) | 待办事项和变更 |
| [`schemas/`](schemas/) | 契约的 JSON Schema |

## 参与贡献

欢迎贡献。请阅读 [`CONTRIBUTING.md`](CONTRIBUTING.md) 和 [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md)。漏洞应按照 [`SECURITY.md`](SECURITY.md) 报告，不要提交到公开 issue 中。

## 许可证

[Apache-2.0](LICENSE)。第三方组件保留其各自的许可证。
