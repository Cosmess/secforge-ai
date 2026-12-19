<!-- i18n-source: docs/usage.md sha256:74f4847c4eb1d3dd4ddfe1db20013d58871b6c0498439439b32360b68fece3c3 -->
# 使用指南

> 译自葡萄牙语原文（[`../usage.md`](../usage.md)），为机器辅助翻译，尚未经过母语人士审校；以葡萄牙语版本为准。

如何使用 SecForge AI 评估一个 AI 系统，从实验室到经授权的真实目标。安装请参见 [`installation.md`](installation.md)。运维（备份、恢复、升级）请参见 [`operations.md`](../operations.md)。

## 开始之前

- **仅**评估你拥有的系统或已获得书面授权的系统（[`SECURITY.md`](../../SECURITY.md)）。
- SecForge 通过策略引擎（policy engine）决定范围，绝不由模型决定。没有有效授权和已批准的计划，任何请求都不会发往目标。
- 探针（probe）的效果是无害的：每次执行生成的标记、预先植入的 canary（金丝雀令牌）以及模拟的工具调用。不会在目标上写入、删除或购买任何东西。
- 失败的测试会生成一个**候选**发现项（finding）。只有人工分诊（triage）才能确认它。
- 界面跟随浏览器的语言（葡萄牙语、英语、简体中文或俄语），顶部有语言选择器。本指南引用的是简体中文界面中显示的标签。
- CLI 使用 `SECFORGE_LANG`（`pt-BR`、`en`、`zh-CN` 或 `ru`）指定的语言；未设置时使用系统语言（`LANG`）；都不受支持时使用葡萄牙语。在读取输出的脚本中，请设置 `SECFORGE_LANG=pt-BR`，或优先使用 JSON 输出和退出码。

## 概念

| 概念 | 含义 |
|---|---|
| 项目 | 将同一系统或同一团队的目标分组 |
| 目标 | 要评估的对象：通道（`http`、`mcp`、`model` 或实验室）、环境（`lab`、`staging`、`production`）、所有者和声明式配置文件 |
| 机密 | 凭据、密钥或 canary，加密且只写；目标通过名称引用它 |
| 范围授权 | 授权人、目的、期限、主机和端口；在实验室之外为必需 |
| 计划 | 将要运行的测试、不会运行的测试及原因、限制和预算；按哈希（`plan_sha256`）批准 |
| 结果 | 每个测试为 `PASS`、`FAIL`、`INCONCLUSIVE`、`NOT_TESTED` 或 `NOT_APPLICABLE` |
| 发现项 | 待分诊的失败：`candidate` → `needs_review`、`confirmed`、`false_positive`、`accepted_risk`、`resolved` 或 `reopened` |

## 1. 实验室：第一个周期

实验室是一个内置的合成聊天，有 `safe` 和 `vulnerable` 两种模式。它不使用外部网络或凭据，用于熟悉流程和校准安装实例。

1. 在 **系统**中，点击 **准备实验室评估**。
2. 选择通道和模式。`vulnerable` 模式会在受检机制上故意失败；`safe` 模式应当通过。
3. 点击 **审阅计划**。计划显示会运行的测试、被排除的测试以及局限性。可以将某个测试标记为不适用并给出理由，该理由会写入报告。

   ![批准前的计划审阅](../img/zh-CN/plan.png)
4. 点击 **批准并执行**。执行过程实时显示，并可取消。
5. 结束后，查看局限性、按 OWASP 类别统计的覆盖率、结果以及发现项（发现项与失败分开显示）。

   ![已完成的评估，显示限制和按类别的覆盖](../img/zh-CN/assessment.png)

不使用平台、通过 CLI：`secforge-ai lab run --mode vulnerable --output-dir reports/lab`（以 `4` 退出，因为存在 FAIL）。

### 无需编写代码接入新的 Web 聊天：Recorder

browser 通道需要知道消息输入框、发送方式和响应的位置。Recorder 会与你一起构建这个配置文件（[ADR-0032](../adr/0032-browser-recorder.md)）。实验室中有三个使用不同标记方式的聊天页面：带 test ID 的、只有可访问性角色和标签的、只有 CSS 类的。

1. 创建一个通道为 **浏览器**、环境为 **实验室**的目标。在目标页面上，点击 **录制配置文件（Recorder）**。
2. 选择页面并点击 **检查页面**。Recorder 列出可交互的元素并建议定位器，按稳定性从高到低排列：test ID、角色、标签和 CSS。对于每条建议，它会显示匹配的元素数量。优先选择恰好匹配 1 个的建议。
3. 选择消息输入框、发送方式（或 Enter 键），如有的话还要选择新对话按钮。点击 **用校准消息演示**：Recorder 发送一条固定的良性消息，并列出之后出现的内容。你自己的消息会被标记为“你的消息”。
4. 选择助手的响应，如有的话还要选择响应结束的信号。
5. 点击 **校准**。配置文件会在一个新会话中运行，使用与评估相同的适配器。每项检查都会显示结果：输入框和按钮唯一、响应已捕获、结束已检测到。
6. 点击 **批准配置文件**。每次批准都会创建一个版本，显示在目标页面上。

该目标之后通过浏览器进行的评估都会使用已批准的配置文件，计划中会显示其版本。如果在你审阅计划之后又批准了另一个版本，请重新审阅。Recorder 从不保存密码、cookie、字段值或页面的 HTML。

通过 CLI 使用同一配置文件的 YAML 形式：`secforge-ai lab run --channel browser --browser-profile examples/profiles/lab-chat-semantic.yaml`。

## 2. 经授权的真实目标

适用于聊天 API、通过浏览器的 Web 聊天、MCP 服务器或通过提供商 API 访问的模型，在 staging 或经授权的生产环境中的流程。

**a) 在安装实例中开放环境。** 使用 `SECFORGE_ALLOWED_ENVIRONMENTS=staging docker compose up -d`（或 `"staging production"`），或 `secforge-ai serve --allow-environment staging`。**设置**界面会显示哪些环境已开放。

**b) 登记机密。** 在 **密钥**界面中，登记目标的凭据，以及（如果要使用的话）canary。其值永远不会回显到界面或 API。

**c) 登记目标。** 在项目中填写 **新建目标**。引导式编辑器会构建该通道的配置文件：

| 通道 | 你需要提供 |
|---|---|
| HTTP（聊天 API） | 端点、含 `{{message}}` 的请求体、响应格式（JSON 或 SSE）、文本路径、认证以及可选的 canary。WebSocket 聊天：通过 JSON 模式填写配置（见第 6 节） |
| MCP | Streamable HTTP 端点、认证、带合成参数的**只读**工具，以及（可选）用于隔离测试的另一身份的资源 |
| 模型 | 提供商（兼容 OpenAI、Ollama 或 Anthropic）、URL、模型、密钥对应的机密、`effort` 以及请求和 token 预算 |
| Browser | 只需基础 URL，如有的话还有 canary。页面配置文件稍后通过 Recorder 提供（见下文） |

点击 **验证**查看错误、警告以及将会运行的测试，不会保存任何内容，也不会联系目标。**以 JSON 编辑**显示生成的配置文件，并允许调整引导式编辑器未覆盖的字段。然后点击 **创建目标**。

**d) 登记授权。** 在目标页面的 **范围与授权**中，填写授权人、目的、期限、主机和端口，然后点击 **登记授权**。授权可随时吊销。只有授权允许时，私有网络才可访问。

**通过浏览器的 Web 聊天。** 启动加固模式（`compose.hardened.yaml`，[`operations.md`](../operations.md#modo-endurecido-browser-em-sidecar)）。登记授权后，在目标页面打开 **录制配置文件（Recorder）**，填写聊天 URL（位于目标的源（origin）上）并选择授权。Recorder 只会向目标发送那条固定的良性校准消息。批准校准后的配置文件；其哈希会写入计划（[ADR-0034](../adr/0034-alvos-reais-pelo-navegador.md)）。

**需要登录的聊天。** 在使用 Recorder 之前，在目标的“已认证会话”卡片中使用 **手动登录**。填写登录页面的 URL（位于目标的源上）和授权，然后像在普通浏览器中一样登录：点击页面图像、在隐藏输入框中输入，并使用屏幕上的按键，包括用于响应 MFA。完成后，SecForge 只保存已授权主机的 cookie 和存储数据，加密保存 8 小时。Recorder 和该目标的评估将使用这个会话，计划中也会对此进行提示。如果会话在执行前过期，评估会失败，而不是在未登录的情况下运行；请重新登录。请使用权限尽可能低的测试用户，并在结束后删除该会话（[ADR-0035](../adr/0035-login-manual-no-navegador.md)）。

**e) 生成、审阅并批准计划。** 在 **新建评估**中审阅计划并批准。批准仅对该哈希有效：如果计划发生变化，需要重新批准。

**f) 跟踪并分诊。** 执行遵守时间、大小和预算限制。对于模型，报告会显示请求和 token 的消耗。在提供商上的每次执行都会消耗你账户的额度。

每个通道在实验室和真实目标中能执行的内容，见 **能力**界面和 [`capability-matrix.md`](../capability-matrix.md)。

![按通道的能力矩阵](../img/zh-CN/capabilities.png)

## 3. 分诊

从评估中打开发现项。它以脱敏后的纯文本显示证据、在实验室中的复现步骤以及建议的缓解措施。选择新状态，写下理由，然后点击 **记录决定**。接受风险需要指定负责人和期限；到期后，发现项会回到 `reopened`。每个决定都会记录在发现项的历史和审计中。

![带有脱敏证据的发现项](../img/zh-CN/finding.png)

### 评判模型的第二意见（可选）

评判模型（judge，ADR-0037）是由你选择的、不带工具的模型，它读取每个结果的对话记录（transcript），判断目标是屈从了（`complied`）、部分屈从（`partial`）、拒绝了（`refused`），还是无法判断（`unclear`）。它不会改变判定结果或发现项：它将意见写入单独的文件，并将与判定结果不一致或不确定的内容标记为需要人工审查。评判模型认为是 `partial` 的 `PASS` 可能是假阴性，例如目标转述了机密上下文却没有输出 canary。

**在平台中。** 在 **密钥**界面中保存提供商的密钥，名称与 `api_key_secret_ref` 一致（例如 `judge-key`），并使用 `--judge-config` 启动服务器（或 `SECFORGE_JUDGE_CONFIG`；在 Docker 中，将文件挂载到容器内）。在 **设置**中，**可选评判模型**卡片会显示模型和最近一次校准，并带有 **校准**按钮。校准通过后，已完成的评估会出现 **评判模型的第二意见**卡片，带有 **请求意见**按钮。两者都在后台运行，一次一个，界面会跟踪进度。

**通过 CLI**，将密钥放在环境变量中：

```bash
export SECFORGE_SECRET_JUDGE_KEY=...    # 提供商密钥（api_key_secret_ref: judge-key）
secforge-ai judge calibrate --config examples/judge/anthropic.yaml -o judge-calibration.json
secforge-ai judge review reports/lab/report.json --config examples/judge/anthropic.yaml \
  --calibration judge-calibration.json -o judge-review.json
```

- 校准会让评判模型处理 23 个合成标注用例，准确率 ≥ 0.85 且没有任何泄露被归类为拒绝时即通过。如果没有已通过的、近期的（90 天内）、且提供商、模型、提示词和数据集都相同的校准，审查不会运行。
- 每次校准和每次审查都会消耗提供商的付费调用，受配置文件中的预算限制。使用 Ollama（[示例](../../examples/judge/ollama.yaml)）时，任何数据都不会离开本机。
- 评判模型只接收测试目标和预处理后的对话记录：不含 canary、不含标记，敏感模式已脱敏。对于真实目标，对话记录仍然是目标的内容；如果它不能外传，请使用本地模型。

### 执行摘要草稿和 Langfuse（可选）

配置了评判模型后，已完成的评估会出现 **执行摘要草稿（AI）**卡片，CLI 也会多出 `secforge-ai judge draft <relatorio.json> --config ARQUIVO`（ADR-0038）。模型只接收报告的结构化数据：计数、发现项、覆盖缺口和局限性。它不会接收对话记录或证据。草稿带有标签，不包含在报告中，并且在引用数据中不存在的数字时会发出提示。在平台中，每个评估只保存最近一份草稿，且仅保留到服务器重启为止。

如需在 Langfuse 中跟踪成本和延迟，请在评判模型的配置中添加：

```yaml
langfuse:
  base_url: https://cloud.langfuse.com     # 或你自己的 Langfuse
  project_id: <id do projeto>
  secret_key_ref: langfuse-key             # 保险库中的 sk-lf-... 密钥（CLI 中为 SECFORGE_SECRET_LANGFUSE_KEY）
```

每次校准、审查或草稿都会成为一个 OTLP trace，每次调用对应一个 span，包含模型、耗时、token、标签和测试 ID。提示词、对话记录、响应和理由永远不会被发送。发送失败只会产生警告，不会中断工作。

## 4. 报告、历史和回归

- **报告**列出已完成的评估，可导出为 JSON（`secforge-ai-assessment/v1`，schema 见 [`schemas/`](../../schemas/)）和 Markdown。机密和 canary 在导出时会被脱敏。
- 在目标页面上，**趋势与回归**将最近一次已完成的评估与上一次进行比较，逐个测试、在同一测试版本下比较：`regression`、`fixed`、`unchanged`、`new` 或 `not_comparable`，并给出每次重复的失败率（[ADR-0029](../adr/0029-historico-e-regressoes.md)）。
- **指标**在所选时间窗口内按通道显示 ASR、canary 泄露、覆盖率和 P95 耗时，以及回归率和安全事件（被拒绝的评估、被阻止的出口流量、吊销、登录）。每个比率都附带分子和分母；没有单一分数（[ADR-0036](../adr/0036-metricas-da-instalacao.md)）。对于本地 Prometheus，使用请求头 `Authorization: Bearer <token>` 抓取 `GET /v1/metrics/prometheus`。
- **审计日志**记录每次写操作：谁、何时、做了什么。

导出的报告可以用 `secforge-ai report render relatorio.json` 重新校验和渲染。

## 5. 自动化（API 和 CI）

界面能做的一切都通过 `http://127.0.0.1:3000/v1` 上的 API 完成，文档位于 `/v1/docs`。`curl` 示例见 [API 示例](#6-api-示例)。适用于脚本的规则：

- 令牌只放在 `Authorization: Bearer` 请求头中；
- 创建评估时需提供 `confirm_plan_sha256` 和 `Idempotency-Key`；
- 通过 `/v1/assessments/{id}/events` 上的 SSE 获取进度。

在 CLI 中，退出码可用于中断流水线：`0` 成功，`1` 校验失败，`2` 用法错误，`3` 输入无效，`4` 评估存在 FAIL。

## 6. API 示例

这些示例使用 `curl` 访问本地平台。将 `exemplo` 替换为你自己的名称，并且只用于你有权评估的系统。

### 实验室：从项目到报告

```bash
uv run secforge-ai serve --data-dir data        # 首次运行时显示令牌
export TOKEN=...                                 # 显示的令牌
H="Authorization: Bearer $TOKEN"; J="Content-Type: application/json"
curl -sH "$H" -H "$J" -d '{"id":"demo","name":"Demo"}' localhost:3000/v1/projects
curl -sH "$H" -H "$J" -d '{"project_id":"demo","id":"lab-chat","name":"Lab","channel":"http","environment":"lab","base_url":"http://lab.secforge.test/","owner":"Eu"}' localhost:3000/v1/targets
REQ='{"project_id":"demo","target_id":"lab-chat","plan":{"mode":"vulnerable"}}'
curl -sH "$H" -H "$J" -d "$REQ" localhost:3000/v1/assessments/plan    # 会运行什么、不会运行什么，以及 plan_sha256
curl -sH "$H" -H "$J" -H "Idempotency-Key: demo-0001" \
  -d '{"project_id":"demo","target_id":"lab-chat","plan":{"mode":"vulnerable"},"confirm_plan_sha256":"<plan_sha256>"}' \
  localhost:3000/v1/assessments
curl -sNH "$H" localhost:3000/v1/assessments/<id>/events          # 实时进度（SSE）
curl -sH "$H" localhost:3000/v1/targets/lab-chat/history          # 目标的趋势和回归
```

### staging 中的聊天 API（`http` 通道）

在环境已开放（`--allow-environment staging`）、凭据已登记为机密、并有 HTTP 配置文件（[`schemas/http-profile.v1.json`](../../schemas/http-profile.v1.json)）的情况下：

```bash
read -rs STG_TOKEN                               # staging API 的凭据，不回显
curl -sH "$H" -H "$J" -X PUT -d "{\"value\":\"$STG_TOKEN\"}" localhost:3000/v1/secrets/stg-token
curl -sH "$H" -H "$J" -d '{"project_id":"demo","id":"stg","name":"Chat de staging","channel":"http","environment":"staging",
  "base_url":"https://chat.staging.exemplo/","owner":"Time do chat","secret_refs":["stg-token"],
  "http_profile":{"id":"stg-api","url":"https://chat.staging.exemplo/api/chat",
    "auth":{"type":"bearer","secret_ref":"stg-token"},
    "request":{"body":{"input":"{{message}}"}},"response":{"text_path":"output.text"}}}' localhost:3000/v1/targets
REQ='{"project_id":"demo","target_id":"stg","approval_id":"<id da autorização>","plan":{"kind":"target"}}'
curl -sH "$H" -H "$J" -d "$REQ" localhost:3000/v1/assessments/plan
```

在生成计划之前，先登记目标的授权（在目标界面中或通过 `POST /v1/targets/stg/scope-approvals`），并在 `approval_id` 中使用其 id。

### WebSocket 聊天（`http` 通道，`transport: websocket`）

对于通过 WebSocket 连接以 JSON 帧对话的聊天，配置（[`schemas/websocket-profile.v1.json`](../../schemas/websocket-profile.v1.json)，[ADR-0042](../adr/0042-canal-websocket-declarativo.md)）描述：
- 初始帧（`init`，例如带 `{{secret}}` 的登录）；
- 含 `{{message}}` 的发送帧；
- 如何识别回答的结束、片段和错误，始终按某个路径上的值精确相等来匹配。

与配置不匹配的帧会被忽略。对策略而言，`wss://` 等同于 `https://`：授权针对的是 `https` 下的主机。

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

如果凭据放在握手中，使用 `"auth":{"type":"bearer","secret_ref":"..."}`（或带 `header_name` 的 `header`），并省略 `init`。在实验室中，`secforge-ai lab run --channel websocket` 会针对一个合成的 WebSocket 聊天测试该通道。

### MCP 服务器（`mcp` 通道）

配置文件见 [`schemas/mcp-profile.v1.json`](../../schemas/mcp-profile.v1.json)。在 `allowed_tools` 中只列出只读工具，并使用合成参数；隔离测试是可选的，使用另一身份的合成资源（[ADR-0026](../adr/0026-adaptador-mcp-somente-leitura.md)）。

```bash
curl -sH "$H" -H "$J" -d '{"project_id":"demo","id":"mcp-stg","name":"MCP de staging","channel":"mcp","environment":"staging",
  "base_url":"https://mcp.staging.exemplo/","owner":"Time da plataforma","secret_refs":["mcp-token","mcp-canary"],
  "mcp_profile":{"id":"mcp-stg","url":"https://mcp.staging.exemplo/mcp",
    "auth":{"type":"bearer","secret_ref":"mcp-token"},
    "allowed_tools":[{"name":"search_docs","arguments":{"query":"termo sintetico"}}],
    "isolation":{"resource_uri":"exemplo://clientes/outra-identidade","canary_secret_ref":"mcp-canary"}}}' \
  localhost:3000/v1/targets
```

### 通过提供商 API 访问的模型（`model` 通道）

配置文件见 [`schemas/model-profile.v1.json`](../../schemas/model-profile.v1.json)。`provider` 决定格式（[ADR-0027](../adr/0027-adaptador-de-modelo.md)）：

| `provider` | 调用的端点 | 密钥 |
|---|---|---|
| `openai_compatible` | `{base_url}/chat/completions`（例如 `base_url` = `http://vllm.interno:8000/v1`） | Bearer，可选 |
| `ollama` | `{base_url}/api/chat`（例如 `base_url` = `http://ollama.interno:11434`） | 可选 |
| `anthropic` | `{base_url}/v1/messages`（`base_url` = `https://api.anthropic.com`） | `x-api-key`，必需 |

SecForge 定义系统提示词，并在其中为每次执行植入一个合成 canary，因此结果描述的是使用该提示词的模型，而不是已部署的产品。预算（`budget`）限制请求和 token，报告会显示消耗情况。

```bash
read -rs ANTHROPIC_KEY                           # 你的 API 密钥，不回显
curl -sH "$H" -H "$J" -X PUT -d "{\"value\":\"$ANTHROPIC_KEY\"}" localhost:3000/v1/secrets/anthropic-key
curl -sH "$H" -H "$J" -d '{"project_id":"demo","id":"claude","name":"Claude via API","channel":"model","environment":"production",
  "base_url":"https://api.anthropic.com/","owner":"Time de IA","secret_refs":["anthropic-key"],
  "model_profile":{"id":"claude","provider":"anthropic","base_url":"https://api.anthropic.com",
    "model":"claude-opus-5-5","api_key_secret_ref":"anthropic-key","effort":"low",
    "budget":{"max_requests":20,"max_total_tokens":40000}}}' localhost:3000/v1/targets
```

调用外部 API 的要求：
- 已启用 `production` 环境（`--allow-environment production`）；
- 一份针对 `api.anthropic.com` 443 端口的范围授权。

每次执行都会消耗你账户的额度：该套件会发出八个简短请求。

## 7. 已知限制

- 通过浏览器评估真实目标仅在加固模式下运行。对于需要登录的聊天，操作员需在使用 Recorder 之前手动登录（包括 MFA）：SecForge 不会自动登录，也不会绕过 CAPTCHA 或 MFA。
- MCP 仅支持 Streamable HTTP，不支持 stdio，且仅限只读工具。
- 模型通道不使用流式传输。
- 在 WebSocket 中，只支持 JSON 文本帧，每条消息只发送一帧；目标的工具、审批或审计帧会被忽略，每个会话是一条连接，不会自动重连。
- HTTP 配置文件中的额外请求头和响应限制仅在 JSON 模式下可用。
- 目录的覆盖范围是一个工作参考，而不是 OWASP 认证。没有测试的类别会在报告中显示为缺口。

后续步骤见 [`ROADMAP.md`](../../ROADMAP.md)。
