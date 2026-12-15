# syntax=docker/dockerfile:1
# Imagem da CLI do SecForge AI com o canal browser (ADR-0014).
# Rode com o perfil seccomp de deploy/seccomp/chromium.json; o compose.yaml já faz isso.

ARG PYTHON_IMAGE=python:3.14-slim-trixie@sha256:03d49e06b761277805c529646a538515c22d7b1e2240fc62b704b0e027a2ae2e

FROM ghcr.io/astral-sh/uv:0.13.15@sha256:9e1afff0fa28872489c48436636abdb8b81f1a7cb4ad2052e73cb28b834f0027 AS uv

FROM ${PYTHON_IMAGE} AS build
COPY --from=uv /uv /usr/local/bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    UV_PROJECT_ENVIRONMENT=/opt/venv
WORKDIR /src
COPY pyproject.toml uv.lock README.md LICENSE ./
RUN uv sync --locked --no-dev --extra browser --no-install-project
COPY src ./src
RUN uv sync --locked --no-dev --extra browser --no-editable

FROM ${PYTHON_IMAGE} AS runtime
LABEL org.opencontainers.image.title="secforge-ai" \
      org.opencontainers.image.description="Avaliação de segurança de aplicações de IA" \
      org.opencontainers.image.source="https://github.com/Cosmess/secforge-ai" \
      org.opencontainers.image.licenses="Apache-2.0"
ENV PATH=/opt/venv/bin:$PATH \
    PLAYWRIGHT_BROWSERS_PATH=/ms-playwright \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1
COPY --from=build /opt/venv /opt/venv
# libatomic1: exigida pelo driver Node do Playwright no Debian slim, antes do --with-deps.
RUN apt-get update \
 && apt-get install -y --no-install-recommends libatomic1 \
 && playwright install --with-deps --only-shell chromium \
 && rm -rf /var/lib/apt/lists/* \
 && useradd --uid 10001 --create-home --shell /usr/sbin/nologin secforge \
 && mkdir /work && chown secforge:secforge /work
USER 10001:10001
WORKDIR /work
ENTRYPOINT ["secforge-ai"]
CMD ["doctor"]
