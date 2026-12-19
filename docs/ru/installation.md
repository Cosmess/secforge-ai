<!-- i18n-source: docs/installation.md sha256:fe3059cdbe570d2b9747f205033ec0a9bc0aa07f7a0ea90b6e2ff5578cbe1f4d -->
# Установка

> Переведено с португальского оригинала ([`../installation.md`](../installation.md)) с помощью машинного перевода и ещё не проверено носителем языка; приоритет имеет португальская версия.

Три способа установить SecForge AI. В большинстве случаев используйте **опубликованный образ**: он содержит API, интерфейс, очередь, SQLite и Chromium с песочницей, уже проверенные на `linux/amd64` и `linux/arm64`.

| Способ | Когда использовать | Требования |
|---|---|---|
| [Опубликованный образ (GHCR)](#1-опубликованный-образ-ghcr) | Использовать платформу | Docker с Compose v2; `cosign` для проверки подписи |
| [Локально собранный образ](#2-локально-собранный-образ) | Проверить версию из исходного кода | Docker с Compose v2 и BuildKit |
| [Из исходного кода](#3-из-исходного-кода) | Разрабатывать или использовать только CLI | Python 3.12+, [uv](https://docs.astral.sh/uv/) (или pip); Node 22.12+ для интерфейса |

Во всех вариантах платформа слушает только `127.0.0.1` и по умолчанию оценивает **только синтетическую лабораторию**. Реальные цели требуют явного включения (opt-in) в установке, авторизации области (scope) и утверждения плана ([ADR-0025](../adr/0025-avaliacao-de-alvos-reais.md)).

## 1. Опубликованный образ (GHCR)

Образ находится в `ghcr.io/cosmess/secforge-ai:<versão>`, без тега `latest`: фиксируйте версию или digest.

**Проверьте перед запуском.** Подпись keyless (cosign) и выпущена для release-workflow репозитория:

```bash
VERSION=0.3.0
cosign verify ghcr.io/cosmess/secforge-ai:$VERSION \
  --certificate-identity "https://github.com/Cosmess/secforge-ai/.github/workflows/release.yml@refs/tags/v$VERSION" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
```

SBOM и происхождение (provenance) тоже можно проверить; команды — в [`operations.md`](../operations.md#imagem-publicada-ghcr).

**Запускайте с `compose.yaml` из репозитория.** Он применяет рекомендуемую изоляцию: порт только на `127.0.0.1`, пользователь без root, `cap-drop ALL`, `no-new-privileges`, файловая система только для чтения и профиль seccomp для Chromium.

```bash
git clone --branch v$VERSION https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
SECFORGE_IMAGE=ghcr.io/cosmess/secforge-ai:$VERSION docker compose up -d   # без --build
docker compose ps                                                         # дождитесь "healthy"
docker compose exec secforge secforge-ai token rotate                     # показывает токен один раз
```

Клонирование нужно, чтобы получить `compose.yaml` и профиль `deploy/seccomp/chromium.json`. Без профиля оценки через канал browser намеренно завершаются ошибкой, вместо того чтобы запускать браузер без песочницы ([ADR-0014](../adr/0014-chromium-em-container.md)).

**Усиленный режим.** Для реальных целей через канал browser запускайте `compose.hardened.yaml`. В нём Chromium работает в отдельном контейнере без маршрута наружу ([ADR-0033](../adr/0033-browser-em-sidecar.md)):

```bash
SECFORGE_IMAGE=ghcr.io/cosmess/secforge-ai:$VERSION docker compose -f compose.hardened.yaml up -d
docker compose -f compose.hardened.yaml exec secforge secforge-ai token rotate
```

Подробности — в [`operations.md`](../operations.md#modo-endurecido-browser-em-sidecar).

## 2. Локально собранный образ

```bash
git clone https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
docker compose up -d --build
docker compose exec secforge secforge-ai token rotate
```

Локальный образ называется `secforge-ai:local`. Чтобы запустить его без compose, с теми же защитами, см. [`operations.md`](../operations.md#subir).

## 3. Из исходного кода

```bash
git clone https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
uv sync --locked --all-extras            # CLI, API (extra server), browser и MCP
uv run playwright install chromium       # только для канала browser
uv run secforge-ai doctor                # проверяет Python, зависимости, каталог и политику
```

С pip устанавливайте только то, что будете использовать: `pip install .` (CLI), `pip install '.[server]'` (API), `'.[browser]'` (канал browser, плюс `playwright install chromium`) или `'.[mcp]'` (канал MCP).

Для интерфейса соберите build и укажите его в `serve`:

```bash
npm --prefix web ci && npm --prefix web run build
uv run secforge-ai serve --data-dir data --ui-dir web/dist   # показывает токен при первом запуске
```

Promptfoo опционален и устанавливается отдельно, в фиксированной версии: `npm install --prefix ~/.cache/secforge-promptfoo promptfoo@0.128.0` и `SECFORGE_PROMPTFOO_BIN=~/.cache/secforge-promptfoo/node_modules/.bin/promptfoo` ([ADR-0018](../adr/0018-promptfoo-como-executor-isolado.md)).

Опциональный судья (ADR-0037) включается через `--judge-config ARQUIVO` или `SECFORGE_JUDGE_CONFIG` ([примеры](../../examples/judge/)). В Docker смонтируйте файл в контейнер (например, `./judge.yaml:/config/judge.yaml:ro`) и укажите на него переменную. Ключ провайдера задаётся на экране «Секреты», никогда не в файле. Подробности — в [`usage.md`](usage.md).

## Первый вход

1. Откройте `http://127.0.0.1:3000` (или порт, заданный в `SECFORGE_HOST_PORT`).
2. Вставьте токен, показанный `token rotate` (или `serve` при первом запуске). Он хранится только во вкладке браузера (`sessionStorage`).

   ![Экран первого входа](../img/ru/login.png)
3. В разделе **Система** проверьте диагностику и нажмите **Подготовить оценку лаборатории**. Это создаёт синтетические проект и цель и ведёт к плану.

   ![Экран «Система» с проверками установки](../img/ru/system.png)
4. Просмотрите план, утвердите его и следите за выполнением. В режиме `vulnerable` тесты намеренно проваливаются и создают **кандидатов** в находки (findings).

Полное пошаговое руководство, в том числе для реальных целей, — в [`usage.md`](usage.md).

## Проверка установки

| Проверка | Команда | Ожидается |
|---|---|---|
| Состояние контейнера | `docker compose ps` | `healthy` |
| Диагностика | `docker compose exec secforge secforge-ai doctor` | все строки `[OK]` |
| Лаборатория через CLI | `docker compose run --rm secforge lab run --channel browser --mode vulnerable` | завершается с `4` (есть FAIL, как и ожидается) |
| Параметры установки | экран **Настройки** или `GET /v1/settings` | открытые окружения, каталог данных, песочница, где работает Chromium |

## Удаление

```bash
docker compose down        # останавливает и удаляет контейнер; данные остаются в томе
docker volume rm secforge-ai_secforge-data   # удаляет БД, ключ секретов и доказательства
```

Сделайте резервную копию перед удалением тома ([`operations.md`](../operations.md#backup)).
