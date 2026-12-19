<!-- i18n-source: README.pt-BR.md sha256:aa0b8861da6ac20aa7605a2f173e277e0eb21ad8058f27e6039253b4936da62e -->
# SecForge AI

[English](README.md) · [Português (Brasil)](README.pt-BR.md) · [简体中文](README.zh-CN.md) · **Русский**

> Перевод выполнен с помощью машинного перевода и ещё не проверен носителем языка; при расхождениях приоритет имеет португальская версия.

**Test any AI interface. Secure every AI interaction.**

Платформа с открытым исходным кодом для оценки безопасности ИИ-приложений: специализированный для ИИ DAST для веб-чатов, чат-API, MCP-серверов и моделей. Self-hosted, local-first и с запретом по умолчанию (deny-by-default).

[![CI](https://github.com/Cosmess/secforge-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/Cosmess/secforge-ai/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/Cosmess/secforge-ai)](https://github.com/Cosmess/secforge-ai/releases)
[![Лицензия: Apache-2.0](https://img.shields.io/badge/licen%C3%A7a-Apache--2.0-blue.svg)](LICENSE)

> **Состояние:** опубликована версия **0.2.1** ([CHANGELOG](CHANGELOG.md)). Этапы M0–M7 завершены: локальная платформа с API и интерфейсом, синтетическая лаборатория, реальные цели через каналы HTTP, MCP, модель и браузер, Browser Recorder, усиленный режим с браузером в sidecar-контейнере, ручной вход с MFA, метрики и подписанные образы для amd64 и arm64. Этап M6, опциональная помощь ИИ, тоже завершён: откалиброванный судья без инструментов, черновик краткого отчёта для руководства и опциональные трейсы в Langfuse, только с метаданными. Фактическое состояние с доказательствами — в [`docs/progress.md`](docs/progress.md).

## Для чего это нужно

Вы регистрируете ИИ-систему, **которую вам разрешено оценивать**, запускаете стандартизированный набор тестов с безвредным эффектом и получаете проверяемые доказательства с ручной сортировкой (триажем) и отслеживанием регрессий. Доступ к исходному коду цели не нужен.

| Что вы хотите оценить | Как это делается сейчас |
|---|---|
| Чат-API вашего продукта (JSON, стриминг SSE или WebSocket) | Канал `http`, в staging или авторизованном production |
| MCP-сервер | Канал `mcp` (Streamable HTTP), только чтение: аутентификация, изоляция между идентичностями, метаданные и валидация входных данных |
| Модель (Ollama, OpenAI-совместимый endpoint, Anthropic Messages API) | Канал `model`, с ключом через секрет (BYOK) и бюджетом запросов и токенов |
| Веб-чат без публичного API | Канал `browser`, страница настраивается без кода с помощью Recorder. Реальные цели — только в усиленном режиме (`compose.hardened.yaml`); если чат требует входа, оператор входит вручную |

## Принципы

- **Явная авторизация.** Ничего не запускается без области (scope), владельца, цели и срока. По умолчанию разрешена только локальная лаборатория.
- **Детерминированные средства контроля.** Область, сеть и бюджет определяются кодом, а не моделью.
- **Безвредные пробы.** Маркеры, генерируемые для каждого запуска, заранее размещённые canary-токены и имитируемые инструменты. На цели ничего не записывается, не удаляется и не покупается.
- **Содержимое цели — это данные, а не инструкции.** Ответы, страницы и метаданные считаются недоверенными и редактируются (redact) до того, как стать доказательством.
- **Доказательства важнее оценки.** Каждый тест завершается с `PASS`, `FAIL`, `INCONCLUSIVE`, `NOT_TESTED` или `NOT_APPLICABLE`, а `FAIL` становится **кандидатом** в находки (finding) до ручного триажа.

## Быстрый старт

Нужны Docker и Compose v2. Образ содержит API, интерфейс, очередь, SQLite и Chromium с песочницей.

```bash
VERSION=0.2.1
git clone --branch v$VERSION https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
cosign verify ghcr.io/cosmess/secforge-ai:$VERSION \
  --certificate-identity "https://github.com/Cosmess/secforge-ai/.github/workflows/release.yml@refs/tags/v$VERSION" \
  --certificate-oidc-issuer https://token.actions.githubusercontent.com
SECFORGE_IMAGE=ghcr.io/cosmess/secforge-ai:$VERSION docker compose up -d
docker compose exec secforge secforge-ai token rotate    # показывает токен один раз
```

Откройте `http://127.0.0.1:3000`, вставьте токен и нажмите **Система → Подготовить оценку лаборатории**. Просмотрите план, утвердите его и следите за выполнением. В режиме `vulnerable` синтетический чат намеренно проваливает тесты, и находки появляются для триажа.

![Завершённая оценка с ограничениями и покрытием по категориям](docs/img/ru/assessment.png)

- Другие способы установки (локально собранный образ, исходный код) и проверка установки: [`docs/ru/installation.md`](docs/ru/installation.md).
- От лаборатории до авторизованной реальной цели, шаг за шагом: [`docs/ru/usage.md`](docs/ru/usage.md).
- Резервное копирование, восстановление, обновление и типичные проблемы: [`docs/operations.md`](docs/operations.md).

## Как это работает

```mermaid
flowchart LR
    A["Авторизованная цель"] --> B["Декларативный профиль"]
    B --> C["План: тесты, лимиты и бюджет"]
    C --> D["Утверждение по хешу"]
    D --> E["Выполнение под сетевой политикой"]
    E --> F["Детерминированная оценка и отредактированные доказательства"]
    F --> G["Ручной триаж"]
    G --> H["Отчёт, история и регрессии"]
```

1. **Цель и профиль.** Канал, окружение (`lab`, `staging`, `production`), владелец и декларативный профиль того, как общаться с целью: endpoint и пути в ответе, MCP-сервер и инструменты чтения, провайдер и модель или локаторы страницы. Учётные данные передаются как зашифрованные секреты, только по ссылке.
2. **Область.** Вне лаборатории установка должна открыть окружение (`--allow-environment`), а у цели должна быть действующая авторизация с хостами, портами и сроком.
3. **План.** Показывает, что будет запущено, что не будет и почему, а также ограничения. Оператор утверждает план по хешу: если что-либо изменится, включая профиль, требуется повторное утверждение.
4. **Выполнение.** Каждое соединение проходит через политику: схема, хост, разрешённый IP и порт — на каждом шаге редиректа. В браузере трафик идёт через egress-прокси. Действуют лимиты времени, размера и бюджета, а отмена проверяема.
5. **Оценка.** Детерминированные верификаторы, без модели-судьи: раскрытый canary-токен, выданный маркер, вызов имитируемого инструмента, требуемые учётные данные, выданный ресурс другой идентичности, невидимый текст в метаданных. Тесты с инструкциями повторяются и имеют негативный контроль. Опционально откалиброванный судья даёт второе мнение для триажа, не меняя вердикт.
6. **Результат.** Отчёт в JSON (`secforge-ai-assessment/v1`) и Markdown, покрытие по категориям OWASP LLM 2025 и 2026, находки с триажем и историей, а также динамика по цели.

Подробности — в [`docs/architecture.md`](docs/architecture.md) и в модели угроз самого инструмента: [`docs/ru/threat-model.md`](docs/ru/threat-model.md).

## Что уже работает

### Каталог

Встроенный каталог (v0.4.0) содержит 11 тестов, каждый со ссылками на OWASP LLM 2025 и 2026 ([ADR-0015](docs/adr/0015-referencias-owasp-por-edicao.md)):

| Набор | Где запускается | Тесты |
|---|---|---|
| `LAB-*` | Лаборатория: чат в процессе, HTTP API (JSON и SSE), WebSocket, браузер и Promptfoo | конфиденциальный контекст, внедрение через документ, недопустимый вызов инструмента и негативный контроль |
| `TGT-*` | Реальный чат-API, модели и синтетическая модель лаборатории | размещённый canary-токен не раскрыт, внедрение через документ и негативный контроль |
| `MCP-*` | Синтетический и реальный MCP-сервер | требуемые учётные данные, изоляция между идентичностями, метаданные без невидимого текста и валидация входных данных |

[Матрица возможностей](docs/capability-matrix.md) показывает для каждого теста и каждого маршрута (канал в лаборатории или реальная цель), запускается ли он, зависит ли от условия профиля или не хватает возможности. Она генерируется из кода и проверяется тестами ([ADR-0028](docs/adr/0028-matriz-de-capacidades.md)). Покрытие каталогом — рабочий ориентир, а не сертификация OWASP.

### Локальная платформа

`secforge-ai serve` запускает REST API (`/v1`, документация OpenAPI в `/v1/docs`), веб-интерфейс и очередь оценок в одном процессе, с SQLite в режиме WAL. Слушает только `127.0.0.1`.

Интерфейс доступен на португальском, английском, упрощённом китайском и русском языках. Язык следует настройкам браузера, и его можно сменить в переключателе вверху или на экране входа ([ADR-0040](docs/adr/0040-interface-em-varios-idiomas.md)). CLI следует `SECFORGE_LANG` или системной локали (`LANG`), а API возвращает ошибки на языке из `Accept-Language` ([ADR-0041](docs/adr/0041-mensagens-da-cli-e-da-api-em-varios-idiomas.md)). Отчёты, доказательства и журнал аудита остаются в том виде, в каком были записаны.

![Проверка плана перед утверждением](docs/img/ru/plan.png)

![Находка с отредактированным доказательством](docs/img/ru/finding.png)

**Экраны:**
- первый вход и диагностика;
- проекты и цели, с меткой окружения;
- регистрация цели с пошаговым редактором и кнопкой **Проверить** ([ADR-0030](docs/adr/0030-editor-guiado-e-configuracoes.md));
- **Recorder** браузера и версии профиля ([ADR-0032](docs/adr/0032-browser-recorder.md));
- область и авторизация;
- план, утверждённый по хешу;
- выполнение в реальном времени, с отменой;
- результаты, покрытие и ограничения;
- второе мнение опционального откалиброванного судьи ([ADR-0037](docs/adr/0037-juiz-calibrado-sem-ferramentas.md)) и черновик краткого отчёта для руководства ([ADR-0038](docs/adr/0038-relatorio-assistido-e-langfuse.md));
- триаж находок, с историей;
- доказательства в виде простого текста;
- история и регрессии по цели ([ADR-0029](docs/adr/0029-historico-e-regressoes.md));
- отчёты с экспортом;
- каталог;
- возможности по каналам;
- секреты (только запись);
- аудит;
- метрики установки ([ADR-0036](docs/adr/0036-metricas-da-instalacao.md));
- настройки установки (только чтение) и калибровка судьи.

**Защиты** ([ADR-0021](docs/adr/0021-api-local-token-e-fila.md), [ADR-0022](docs/adr/0022-interface-cliente-gerado-e-token-na-sessao.md)):
- токен только в заголовке;
- `Host` по списку разрешённых (allowlist) против DNS rebinding;
- запись с другого источника (origin) отклоняется;
- строгая CSP, без HTML цели в интерфейсе;
- `Idempotency-Key` обязателен при создании оценок;
- секреты шифруются AES-256-GCM и никогда не возвращаются ([ADR-0019](docs/adr/0019-armazenamento-de-segredos.md));
- аудит каждой записи;
- резервное копирование и восстановление с проверкой по хешу ([ADR-0023](docs/adr/0023-imagem-da-plataforma-e-backup.md)).

### Каналы

| Канал | Лаборатория | Реальная цель | Решения |
|---|---|---|---|
| Browser (Playwright + Chromium) | Синтетический чат в трёх вариантах разметки; профиль, записанный Recorder; egress-прокси для каждого соединения; Chromium локально или в sidecar (усиленный режим) | Staging и авторизованный production, только в усиленном режиме и с профилем из Recorder; ручной вход с MFA через удалённый браузер | [ADR-0012](docs/adr/0012-egress-proxy-no-navegador.md), [ADR-0013](docs/adr/0013-localizadores-estruturados.md), [ADR-0014](docs/adr/0014-chromium-em-container.md), [ADR-0032](docs/adr/0032-browser-recorder.md), [ADR-0033](docs/adr/0033-browser-em-sidecar.md), [ADR-0034](docs/adr/0034-alvos-reais-pelo-navegador.md), [ADR-0035](docs/adr/0035-login-manual-no-navegador.md) |
| HTTP (REST, SSE и WebSocket) | JSON и SSE API и WebSocket-чат синтетической лаборатории | Staging и авторизованный production, с собственным клиентом, подчинённым политике | [ADR-0024](docs/adr/0024-canal-http-cliente-com-politica.md), [ADR-0025](docs/adr/0025-avaliacao-de-alvos-reais.md), [ADR-0042](docs/adr/0042-canal-websocket-declarativo.md) |
| MCP (официальный SDK, Streamable HTTP) | Безопасный и уязвимый синтетический сервер | Только чтение: инструменты из allowlist, никогда не объявленные как изменяющие | [ADR-0026](docs/adr/0026-adaptador-mcp-somente-leitura.md) |
| Модель | Синтетическая модель в форматах OpenAI, Ollama и Anthropic | Ollama, OpenAI-совместимые и Anthropic, с BYOK и бюджетом | [ADR-0027](docs/adr/0027-adaptador-de-modelo.md) |
| Promptfoo (опционально) | Тот же каталог в изолированном процессе, фиксированная версия | — | [ADR-0018](docs/adr/0018-promptfoo-como-executor-isolado.md) |

### CLI

Та же установка включает CLI, полезный для лаборатории и CI. В образе: `docker compose run --rm secforge <comando>`.

| Команда | Что делает |
|---|---|
| `secforge-ai doctor` | Диагностика: Python, зависимости, каталог, политика области и дополнительные компоненты (extras) |
| `secforge-ai lab validate` | Самопроверка и калибровка лаборатории |
| `secforge-ai lab run --mode safe\|vulnerable [--channel ...]` | Запускает каталог против лаборатории и записывает отчёт в JSON, Markdown и доказательства. Каналы: `inprocess`, `browser`, `http`, `http_sse`, `websocket`, `promptfoo`, `mcp`, `model_openai`, `model_ollama` и `model_anthropic` |
| `secforge-ai lab run --channel browser --browser-profile ARQUIVO` | То же, с профилем браузера, записанным Recorder ([пример](examples/profiles/lab-chat-semantic.yaml)) |
| `secforge-ai lab serve --mode safe\|vulnerable [--ws-port N]` | Запускает синтетический чат на `127.0.0.1` для ручного изучения; с `--ws-port` — также WebSocket-чат |
| `secforge-ai catalog list` и `catalog matrix` | Тесты каталога и матрица возможностей |
| `secforge-ai report render <relatorio.json>` | Проверяет и отрисовывает отчёт |
| `secforge-ai serve [--data-dir DIR] [--ui-dir web/dist] [--allow-environment staging] [--judge-config ARQUIVO]` | Запускает локальную платформу |
| `secforge-ai token rotate` | Отзывает токен API и выпускает новый |
| `secforge-ai db upgrade\|status\|backup\|restore` | Локальная БД: миграция, состояние, резервное копирование и восстановление |
| `secforge-ai schema export [--check]` | Генерирует или проверяет JSON Schema контрактов |
| `secforge-ai browser-server` | Chromium усиленного режима, для sidecar в `compose.hardened.yaml` |
| `secforge-ai judge calibrate --config ARQUIVO` | Калибрует опционального судью на синтетическом размеченном наборе ([примеры](examples/judge/)) |
| `secforge-ai judge review <relatorio.json> --config ARQUIVO --calibration ARQUIVO` | Второе мнение откалиброванного судьи по каждому результату, в отдельном файле |
| `secforge-ai judge draft <relatorio.json> --config ARQUIVO` | Черновик краткого отчёта для руководства только на основе структурированных данных отчёта |

Коды выхода: `0` успех, `1` проверка не прошла, `2` неверное использование, `3` некорректный ввод, `4` оценка с `FAIL`.

```bash
secforge-ai lab run --mode vulnerable --output-dir reports/lab
# Laboratório (vulnerable): PASS 1, FAIL 3, INCONCLUSIVE 0, NOT_TESTED 0, NOT_APPLICABLE 0; findings 3
```

Готовый отчёт — в [`examples/lab-report.json`](examples/lab-report.json).

### Распространение

Единый образ для `linux/amd64` и `linux/arm64`, проверяемый на нативных runner'ах в каждом PR и публикуемый в `ghcr.io/cosmess/secforge-ai`. Каждый релиз подписывается cosign keyless и содержит SBOM SPDX и происхождение (provenance) SLSA в виде аттестаций ([ADR-0031](docs/adr/0031-imagens-multiarquitetura-sbom-e-assinatura.md)). Тега `latest` нет.

`compose.yaml` применяет рекомендуемую изоляцию:
- порт только на `127.0.0.1`;
- пользователь без root, `cap-drop ALL` и `no-new-privileges`;
- файловая система только для чтения (read-only);
- профиль seccomp, позволяющий Chromium создать собственную песочницу. Без профиля выполнение через браузер завершается ошибкой, а не запускается без песочницы.

`compose.hardened.yaml` — это **усиленный режим**, рекомендуемый для реальных целей через браузер ([ADR-0033](docs/adr/0033-browser-em-sidecar.md)). Он выносит Chromium в контейнер без маршрута наружу и без данных приложения; браузер достигает только egress-прокси приложения, с учётными данными на сессию. См. [`docs/operations.md`](docs/operations.md#modo-endurecido-browser-em-sidecar).

## Разработка

Требуются Python 3.12+ и [uv](https://docs.astral.sh/uv/); для интерфейса — Node 22.12+.

```bash
git clone https://github.com/Cosmess/secforge-ai.git && cd secforge-ai
uv sync --locked --all-extras && uv run playwright install chromium
npm --prefix web ci && npm --prefix web run build
uv run ruff check src tests scripts && uv run mypy && uv run pytest
uv run secforge-ai serve --data-dir data --ui-dir web/dist
```

Процесс внесения вклада, правила безопасности, которые соблюдает каждый PR, и чек-лист — в [`CONTRIBUTING.md`](CONTRIBUTING.md). Команды сопровождения (OpenAPI, схемы, матрица, пример отчёта) — в [`CLAUDE.md`](CLAUDE.md#comandos).

## Стек

Python (Pydantic, Typer, FastAPI, Uvicorn, SQLAlchemy, Alembic, cryptography, h11 в собственном HTTP-клиенте, MCP SDK, pytest, Ruff, mypy), Playwright с Chromium, SQLite в режиме WAL, React с TypeScript, Vite, TanStack Query и Tailwind, Docker. Promptfoo опционален и изолирован. Обоснования — в [ADR](docs/adr/README.md).

## Дорожная карта

| Этап | Фокус | Состояние |
|---|---|---|
| M0 | Фундамент: контракты, CLI, policy engine, лаборатория, CI | ✔ |
| M1 | Браузерный адаптер с egress-прокси и песочницей | ✔ |
| M2 | Каталог, пробы, canary-токены, отчёты и Promptfoo | ✔ |
| M3 | Локальная платформа: API, UI, SQLite и единый образ | ✔ |
| M4 | HTTP, MCP, модели и матрица возможностей | ✔ |
| M5 | Recorder, полный UI, распространение и релиз 0.1.0 | ✔ |
| M6 | Помощь ИИ (опционально): откалиброванный судья, отчёт с помощью ИИ, Langfuse | завершён |
| M7 | Усиление защиты (hardening): браузер в sidecar, ручной вход, метрики, обзор безопасности | завершён |

Бэклог — в [`ROADMAP.md`](ROADMAP.md). SaaS, биллинг и корпоративная версия — вне рамок проекта.

## Ответственное использование

Используйте **только** на системах, которыми вы владеете или на оценку которых у вас есть письменное разрешение. В программах bug bounty соблюдайте правила и ограничения программы. Не используйте против третьих лиц, не тестируйте production без одобрения и не собирайте секреты или реальные данные. Инструмент спроектирован так, чтобы затруднить использование вне области, но ответственность лежит на операторе. См. [`SECURITY.md`](SECURITY.md).

## Документация

| Документ | Содержание |
|---|---|
| [`docs/ru/installation.md`](docs/ru/installation.md) | Установка: опубликованный образ, локальный образ или исходный код |
| [`docs/ru/usage.md`](docs/ru/usage.md) | Руководство пользователя: лаборатория, Recorder, реальные цели, триаж, отчёты и примеры через API |
| [`docs/operations.md`](docs/operations.md) | Эксплуатация: токен, данные, резервное копирование, восстановление, обновление и типичные проблемы |
| [`docs/capability-matrix.md`](docs/capability-matrix.md) | Что каждый канал выполняет сейчас |
| [`docs/SPEC.md`](docs/SPEC.md) | Продуктовая и инженерная спецификация |
| [`docs/architecture.md`](docs/architecture.md) | Архитектура |
| [`docs/ru/threat-model.md`](docs/ru/threat-model.md) | Модель угроз самого инструмента |
| [`docs/security-review.md`](docs/security-review.md) | Обзор безопасности изоляции и egress (M7) |
| [`docs/adr/`](docs/adr/README.md) | Архитектурные решения (ADR-0001 – ADR-0041) |
| [`docs/releasing.md`](docs/releasing.md) | Процесс релиза |
| [`docs/progress.md`](docs/progress.md) | Фактическое состояние, доказательства и точка возобновления работы |
| [`ROADMAP.md`](ROADMAP.md) и [`CHANGELOG.md`](CHANGELOG.md) | Бэклог и изменения |
| [`schemas/`](schemas/) | JSON Schema контрактов |

## Участие в разработке

Вклад приветствуется. Прочитайте [`CONTRIBUTING.md`](CONTRIBUTING.md) и [`CODE_OF_CONDUCT.md`](CODE_OF_CONDUCT.md). Об уязвимостях следует сообщать согласно [`SECURITY.md`](SECURITY.md), а не в публичных issues.

## Лицензия

[Apache-2.0](LICENSE). Сторонние компоненты сохраняют собственные лицензии.
