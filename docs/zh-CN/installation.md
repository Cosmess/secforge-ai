<!-- i18n-source: docs/installation.md sha256:ad91f0cf0add31b3ef4dc8e7a4b1723973d226fb2020f6fee3fe822e4e8ba695 -->
# 安装

> 译自葡萄牙语原文（[`../installation.md`](../installation.md)），为机器辅助翻译，尚未经过母语人士审校；以葡萄牙语版本为准。

SecForge AI 有三种安装方式。大多数情况下请使用**已发布镜像**：它包含 API、界面、队列、SQLite 以及带沙箱的 Chromium，均已在 `linux/amd64` 和 `linux/arm64` 上验证。

| 方式 | 适用场景 | 要求 |
|---|---|---|
| [已发布镜像 (GHCR)](#1-已发布镜像-ghcr) | 使用平台 | 带 Compose v2 的 Docker；用于验证签名的 `cosign` |
| [本地构建的镜像](#2-本地构建的镜像) | 测试某个源代码版本 | 带 Compose v2 和 BuildKit 的 Docker |
| [从源代码安装](#3-从源代码安装) | 开发或仅使用 CLI | Python 3.12+、[uv](https://docs.astral.sh/uv/)（或 pip）；界面需要 Node 22.12+ |

无论哪种方式，平台都只监听 `127.0.0.1`，并且默认**只评估合成实验室**。真实目标需要安装实例的显式启用（opt-in）、一份范围授权以及对计划的批准（[ADR-0025](../adr/0025-avaliacao-de-alvos-reais.md)）。

## 1. 已发布镜像 (GHCR)

镜像位于 `ghcr.io/cosmess/secforge-ai:<versão>`，没有 `latest` 标签：请固定版本或摘要（digest）。

**运行前先验证。** 签名为 keyless（cosign），签发给本仓库的 release 工作流：

```bash
VERSION=0.2.1
cosign verify ghcr.io/cosmess/secforge-ai:$VERSION \
  --certificate-identity "https://github.com/Cosmess/secforge-ai/.github/workflows/release.yml@refs/tags/v$VERSION" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

SBOM 和来源证明（provenance）也可以核验；相关命令见 [`operations.md`](../operations.md#imagem-publicada-ghcr)。

**使用仓库中的 `compose.yaml` 启动。** 它应用推荐的隔离措施：端口仅绑定在 `127.0.0.1`、非 root 用户、`cap-drop ALL`、`no-new-privileges`、只读文件系统以及 Chromium 的 seccomp 配置文件。

```bash
git clone --branch v$VERSION https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
SECFORGE_IMAGE=ghcr.io/cosmess/secforge-ai:$VERSION docker compose up -d   # 不加 --build
docker compose ps                                                         # 等待 "healthy"
docker compose exec secforge secforge-ai token rotate                     # 令牌只显示一次
```

克隆仓库是为了获取 `compose.yaml` 和配置文件 `deploy/seccomp/chromium.json`。没有该配置文件时，通过 browser 通道的评估会故意失败，而不是在无沙箱的情况下运行浏览器（[ADR-0014](../adr/0014-chromium-em-container.md)）。

**加固模式。** 若要通过 browser 通道评估真实目标，请启动 `compose.hardened.yaml`。在该模式下，Chromium 运行在一个独立的、没有外部路由的容器中（[ADR-0033](../adr/0033-browser-em-sidecar.md)）：

```bash
SECFORGE_IMAGE=ghcr.io/cosmess/secforge-ai:$VERSION docker compose -f compose.hardened.yaml up -d
docker compose -f compose.hardened.yaml exec secforge secforge-ai token rotate
```

详情见 [`operations.md`](../operations.md#modo-endurecido-browser-em-sidecar)。

## 2. 本地构建的镜像

```bash
git clone https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
docker compose up -d --build
docker compose exec secforge secforge-ai token rotate
```

本地镜像名为 `secforge-ai:local`。如需在不使用 compose 的情况下以相同防护措施运行，参见 [`operations.md`](../operations.md#subir)。

## 3. 从源代码安装

```bash
git clone https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
uv sync --locked --all-extras            # CLI、API（server 扩展）、browser 和 MCP
uv run playwright install chromium       # 仅 browser 通道需要
uv run secforge-ai doctor                # 检查 Python、依赖、目录和策略
```

使用 pip 时，只安装你要用的部分：`pip install .`（CLI）、`pip install '.[server]'`（API）、`'.[browser]'`（browser 通道，另需 `playwright install chromium`）或 `'.[mcp]'`（MCP 通道）。

对于界面，先构建，再让 `serve` 指向构建结果：

```bash
npm --prefix web ci && npm --prefix web run build
uv run secforge-ai serve --data-dir data --ui-dir web/dist   # 首次运行时显示令牌
```

Promptfoo 是可选的，需单独安装固定版本：`npm install --prefix ~/.cache/secforge-promptfoo promptfoo@0.128.0` 以及 `SECFORGE_PROMPTFOO_BIN=~/.cache/secforge-promptfoo/node_modules/.bin/promptfoo`（[ADR-0018](../adr/0018-promptfoo-como-executor-isolado.md)）。

可选的评判模型（ADR-0037）通过 `--judge-config ARQUIVO` 或 `SECFORGE_JUDGE_CONFIG` 启用（[示例](../../examples/judge/)）。在 Docker 中，将该文件挂载到容器内（例如 `./judge.yaml:/config/judge.yaml:ro`），并让该变量指向它。提供商的密钥放在“密钥”界面中，绝不放在文件里。详情见 [`usage.md`](usage.md)。

## 首次访问

1. 打开 `http://127.0.0.1:3000`（或 `SECFORGE_HOST_PORT` 中定义的端口）。
2. 粘贴 `token rotate`（或首次运行时的 `serve`）显示的令牌。它只保存在浏览器标签页中（`sessionStorage`）。

   ![首次访问页面](../img/zh-CN/login.png)
3. 在 **系统**中查看诊断信息，然后点击 **准备实验室评估**。这会创建一个合成项目和合成目标，并进入计划页面。

   ![显示安装检查的系统页面](../img/zh-CN/system.png)
4. 审阅计划、批准并跟踪执行。在 `vulnerable` 模式下，测试会故意失败并生成**候选**发现项（finding）。

完整的分步说明（包括真实目标）见 [`usage.md`](usage.md)。

## 检查安装

| 检查项 | 命令 | 预期 |
|---|---|---|
| 容器健康状态 | `docker compose ps` | `healthy` |
| 诊断 | `docker compose exec secforge secforge-ai doctor` | 所有行均为 `[OK]` |
| 通过 CLI 运行实验室 | `docker compose run --rm secforge lab run --channel browser --mode vulnerable` | 以 `4` 退出（存在 FAIL，符合预期） |
| 安装实例选项 | **设置**界面或 `GET /v1/settings` | 已开放的环境、数据目录、沙箱、Chromium 的运行位置 |

## 卸载

```bash
docker compose down        # 停止并移除容器；数据保留在卷中
docker volume rm secforge-ai_secforge-data   # 删除数据库、机密密钥和证据
```

删除卷之前请先备份（[`operations.md`](../operations.md#backup)）。
