# syntax=docker/dockerfile:1
# Imagem única do SecForge AI: API, UI, fila e canal browser (ADR-0014, ADR-0023).
# Rode com o perfil seccomp de deploy/seccomp/chromium.json; o compose.yaml já faz isso.

ARG PYTHON_IMAGE=python:3.14-slim-trixie@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e
ARG NODE_IMAGE=node:24.24.0-trixie-slim@sha256:dba4ec110a0d6a2f5c030319586a231e634325e344b80577e25f9cbf303aa6f7

FROM ghcr.io/astral-sh/uv:0.13.15@sha256:9e1afff0fa28872489c48436636abdb8b81f1a7cb4ad2052e73cb28b834f0027 AS uv

# Build da interface: só o resultado estático (dist/) vai para a imagem final, sem Node.
FROM ${NODE_IMAGE} AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --ignore-scripts --no-audit --no-fund
COPY web/ ./
RUN npm run build

FROM ${PYTHON_IMAGE} AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --locked --no-dev --extra browser --extra mcp --extra server --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --extra browser --extra mcp --extra server --no-editable

FROM ${PYTHON_IMAGE} AS runtime
LABEL org.opencontainers.image.title="secforge-ai" \
      org.opencontainers.image.description="Avaliação de segurança de aplicações de IA" \
      org.opencontainers.image.source="https://github.com/Cosmess/secforge-ai" \
      org.opencontainers.image.licenses="Apache-2.0"
# SECFORGE_HOST=0.0.0.0 só dentro do contêiner: publique a porta em 127.0.0.1 (compose.yaml).
# SECFORGE_PRINT_TOKEN=0: o token não vai para os logs do contêiner; gere com `token rotate`.
ENV PATH=/opt/venv/bin:$PATH \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    SECFORGE_DATA_DIR=/data \
    SECFORGE_UI_DIR=/opt/secforge/ui \
    SECFORGE_HOST=0.0.0.0 \
    SECFORGE_PORT=3000 \
    SECFORGE_PRINT_TOKEN=0
COPY --from=build /opt/venv /opt/venv
# libatomic1: exigida pelo driver Node do Playwright no Debian slim, antes do --with-deps.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libatomic1 \
 && playwright install --with-deps --only-shell chromium \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 10001 --create-home --shell /usr/sbin/nologin secforge \
 && mkdir -m 0700 /data && chown secforge:secforge /data \
 && mkdir /work && chown secforge:secforge /work
COPY --from=web /web/dist /opt/secforge/ui
USER 10001:10001
WORKDIR /work
VOLUME ["/data"]
EXPOSE 3000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
  CMD ["python", "-c", "import os, urllib.request as u; u.urlopen('http://127.0.0.1:%s/v1/health' % os.environ.get('SECFORGE_PORT', '3000'), timeout=4)"]
ENTRYPOINT ["secforge-ai"]
CMD ["serve"]
