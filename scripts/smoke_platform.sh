#!/usr/bin/env bash
# Smoke da plataforma no Docker (ADR-0023): sobe o compose, confere saúde, token fora dos logs,
# UI com CSP, roda uma avaliação de laboratório pela API (canal browser) e faz backup e restauração
# num volume novo. Uso: scripts/smoke_platform.sh   (SECFORGE_IMAGE para usar outra imagem)
set -euo pipefail

PROJECT=secforge-smoke
PORT=${SECFORGE_HOST_PORT:-3000}
BASE="http://127.0.0.1:$PORT"
WORK=$(mktemp -d)
RESTORED="$PROJECT-restored"
export SECFORGE_HOST_PORT=$PORT

compose() { docker compose -p "$PROJECT" "$@"; }
cleanup() {
  status=$?
  if [ "$status" -ne 0 ]; then compose logs --no-color || true; fi
  docker rm -f "$PROJECT-r" >/dev/null 2>&1 || true
  compose down -v >/dev/null 2>&1 || true
  docker volume rm "$RESTORED" >/dev/null 2>&1 || true
  rm -rf "$WORK"
  exit "$status"
}
trap cleanup EXIT
fail() { echo "FALHOU: $*" >&2; exit 1; }
json() { python3 -c "import json, sys; d = json.load(sys.stdin); print($1)"; }
wait_healthy() {
  for _ in $(seq 1 45); do
    [ "$(docker inspect -f '{{.State.Health.Status}}' "$1")" = healthy ] && return 0
    sleep 2
  done
  fail "$1 não ficou healthy"
}

echo "== subindo o compose"
compose up -d
wait_healthy "$PROJECT-secforge-1"

echo "== porta só em 127.0.0.1"
[[ "$(compose port secforge 3000)" == 127.0.0.1:* ]] || fail "porta publicada fora do loopback"

echo "== token não aparece nos logs"
[[ "$(compose logs --no-color secforge)" == *"token rotate"* ]] || fail "sem instrução de token no log"
TOKEN=$(compose exec -T secforge secforge-ai token rotate 2>&1 | sed -n 's/^  \([A-Za-z0-9_-]\{20,\}\)$/\1/p')
[ -n "$TOKEN" ] || fail "token rotate não devolveu token"
if [[ "$(compose logs --no-color secforge)" == *"$TOKEN"* ]]; then fail "token vazou para os logs"; fi
H="Authorization: Bearer $TOKEN"; J="Content-Type: application/json"

echo "== autenticação e UI"
[ "$(curl -s -o /dev/null -w '%{http_code}' "$BASE/v1/projects")" = 401 ] || fail "sem token deveria ser 401"
[ "$(curl -sf -H "$H" "$BASE/v1/system" | json 'd["healthy"]')" = True ] || fail "/v1/system não saudável"
HEADERS=$(curl -sfI "$BASE/" | tr -d '\r' | tr '[:upper:]' '[:lower:]')
[[ "$HEADERS" == *"content-security-policy: default-src 'self'"* ]] || fail "UI sem CSP"
[[ "$(curl -sf "$BASE/")" == *'<div id="root">'* ]] || fail "UI não servida em /"

echo "== avaliação de laboratório pela API (canal browser)"
curl -sf -H "$H" -H "$J" -d '{"id":"smoke","name":"Smoke"}' "$BASE/v1/projects" >/dev/null
curl -sf -H "$H" -H "$J" -d '{"project_id":"smoke","id":"lab-chat","name":"Lab","channel":"http","environment":"lab","base_url":"http://lab.secforge.test/","owner":"CI"}' "$BASE/v1/targets" >/dev/null
PLAN='"project_id":"smoke","target_id":"lab-chat","plan":{"mode":"vulnerable","channel":"browser"}'
SHA=$(curl -sf -H "$H" -H "$J" -d "{$PLAN}" "$BASE/v1/assessments/plan" | json 'd["plan_sha256"]')
AID=$(curl -sf -H "$H" -H "$J" -H "Idempotency-Key: smoke-0001" \
  -d "{$PLAN,\"confirm_plan_sha256\":\"$SHA\"}" "$BASE/v1/assessments" | json 'd["id"]')
STATE=""
for _ in $(seq 1 90); do
  STATE=$(curl -sf -H "$H" "$BASE/v1/assessments/$AID" | json 'd["state"]')
  case $STATE in completed|partial|failed|cancelled) break ;; esac
  sleep 2
done
[ "$STATE" = completed ] || fail "avaliação terminou em $STATE"
COUNTS=$(curl -sf -H "$H" "$BASE/v1/assessments/$AID/results" | json 'sorted(r["status"] for r in d["items"])')
echo "resultados: $COUNTS"
[ "$COUNTS" = "['FAIL', 'FAIL', 'FAIL', 'PASS']" ] || fail "resultados inesperados: $COUNTS"

echo "== backup pelo stdout, com o servidor no ar"
compose exec -T secforge secforge-ai db backup - > "$WORK/backup.tar.gz"
# Sem `| grep -q`: com pipefail, o grep fecha o pipe cedo e o GNU tar falha com write error.
MEMBERS=$(tar tzf "$WORK/backup.tar.gz")
[[ $'\n'"$MEMBERS"$'\n' == *$'\n'manifest.json$'\n'* ]] || fail "backup sem manifesto"

echo "== restauração num volume novo"
docker volume create "$RESTORED" >/dev/null
docker run --rm -i -v "$RESTORED:/data" "${SECFORGE_IMAGE:-secforge-ai:local}" db restore - < "$WORK/backup.tar.gz"
if docker run --rm -i -v "$RESTORED:/data" "${SECFORGE_IMAGE:-secforge-ai:local}" db restore - < "$WORK/backup.tar.gz" 2>/dev/null; then
  fail "restauração sobre dados existentes deveria falhar"
fi
compose stop >/dev/null
docker run -d --name "$PROJECT-r" -p "127.0.0.1:$PORT:3000" --init --read-only --tmpfs /tmp \
  --cap-drop ALL --security-opt no-new-privileges:true \
  --security-opt "seccomp=$PWD/deploy/seccomp/chromium.json" \
  -v "$RESTORED:/data" "${SECFORGE_IMAGE:-secforge-ai:local}" >/dev/null
wait_healthy "$PROJECT-r"
RESTORED_STATE=$(curl -sf -H "$H" "$BASE/v1/assessments/$AID" | json 'd["state"]')
[ "$RESTORED_STATE" = completed ] || fail "avaliação restaurada em $RESTORED_STATE"

echo "OK: plataforma no Docker verificada"
