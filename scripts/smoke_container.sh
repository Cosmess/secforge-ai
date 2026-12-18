#!/usr/bin/env bash
# Verificações da imagem numa arquitetura (ADR-0031): roda nativamente em amd64 e em arm64, no CI
# e no workflow de release antes de qualquer push. Uso: IMAGE=secforge-ai:ci scripts/smoke_container.sh
# EXPECT_ARCH (amd64 ou arm64), se definido, confere a arquitetura da imagem.
set -euo pipefail

IMAGE=${IMAGE:?defina IMAGE}
ROOT=$(cd "$(dirname "$0")/.." && pwd)
cd "$ROOT"
step() { echo "::group::$*" 2>/dev/null || true; echo "== $*"; }
done_step() { echo "::endgroup::" 2>/dev/null || true; }
fail() { echo "FALHOU: $*" >&2; exit 1; }

step "Arquitetura"
arch=$(docker image inspect -f '{{.Architecture}}' "$IMAGE")
echo "imagem $IMAGE: linux/$arch"
if [ -n "${EXPECT_ARCH:-}" ] && [ "$arch" != "$EXPECT_ARCH" ]; then
  fail "esperava linux/$EXPECT_ARCH"
fi
done_step

step "Roda como não-root"
test "$(docker run --rm --entrypoint id "$IMAGE" -u)" = "10001" || fail "usuário diferente de 10001"
done_step

step "Sandbox do Chromium ativo com o perfil seccomp"
docker run --rm --init --cap-drop ALL --security-opt no-new-privileges \
  --security-opt seccomp="$ROOT/deploy/seccomp/chromium.json" \
  --read-only --tmpfs /tmp --tmpfs /home/secforge \
  -v "$ROOT/scripts/probe_chromium_sandbox.py:/opt/probe.py:ro" \
  --entrypoint python "$IMAGE" /opt/probe.py
done_step

step "Laboratório pelo compose (modo vulnerable: saída 4)"
mkdir -p reports && chmod 777 reports
set +e
SECFORGE_IMAGE="$IMAGE" docker compose run --rm secforge lab run --channel browser --mode vulnerable --output-dir reports/ci
rc=$?
set -e
test "$rc" -eq 4 || fail "lab browser saiu com $rc"
test -s reports/ci/report.json || fail "relatório ausente"
done_step

step "Laboratório MCP sem capabilities (modo vulnerable: saída 4)"
set +e
docker run --rm --init --cap-drop ALL --security-opt no-new-privileges \
  --read-only --tmpfs /tmp --tmpfs /home/secforge "$IMAGE" \
  lab run --channel mcp --mode vulnerable --output-dir /tmp/r
rc=$?
set -e
test "$rc" -eq 4 || fail "lab mcp saiu com $rc"
done_step

step "Plataforma no Docker (saúde, token, UI, avaliação, backup e restauração)"
SECFORGE_IMAGE="$IMAGE" scripts/smoke_platform.sh
done_step

step "Modo endurecido (browser em sidecar, rede interna, avaliação pela CLI e pela API)"
SECFORGE_IMAGE="$IMAGE" scripts/smoke_hardened.sh
done_step

step "Sem o perfil seccomp, falha fechada (sem fallback para --no-sandbox)"
set +e
out=$(docker run --rm --init --cap-drop ALL --security-opt no-new-privileges \
  --read-only --tmpfs /tmp --tmpfs /home/secforge "$IMAGE" \
  lab run --channel browser --mode safe --output-dir /tmp/r 2>&1)
rc=$?
set -e
echo "$out"
test "$rc" -eq 1 || fail "sem seccomp saiu com $rc"
echo "$out" | grep -q "não iniciou com sandbox" || fail "mensagem de falha fechada ausente"
done_step

echo "imagem $IMAGE (linux/$arch): todas as verificações passaram"
