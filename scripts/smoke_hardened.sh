#!/usr/bin/env bash
# Smoke do modo endurecido (ADR-0033): sobe compose.hardened.yaml e confere o isolamento do
# browser em sidecar e uma avaliação de laboratório pelo canal browser, pela CLI e pela API.
# Uso: scripts/smoke_hardened.sh   (SECFORGE_IMAGE para usar outra imagem)
set -euo pipefail

PROJECT=secforge-hardened
PORT=${SECFORGE_HOST_PORT:-3000}
BASE="http://127.0.0.1:$PORT"
export SECFORGE_HOST_PORT=$PORT

compose() { docker compose -p "$PROJECT" -f compose.hardened.yaml "$@"; }
cleanup() {
  status=$?
  if [ "$status" -ne 0 ]; then compose logs --no-color || true; fi
  compose down -v >/dev/null 2>&1 || true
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
# Python dentro de um contêiner do compose, lendo o script do stdin.
py_in() { compose exec -T "$1" python -; }

echo "== subindo o compose endurecido"
compose up -d --no-build
wait_healthy "$PROJECT-browser-1"
wait_healthy "$PROJECT-secforge-1"

echo "== sidecar sem porta publicada e sem rota para fora"
if compose port browser 3001 >/dev/null 2>&1; then fail "porta do sidecar publicada"; fi
py_in browser <<'EOF' || fail "o sidecar tem rota padrão"
import sys
with open("/proc/net/route") as f:
    rows = [line.split() for line in f.readlines()[1:]]
sys.exit(1 if any(r[1] == "00000000" for r in rows) else 0)
EOF
NETS=$(docker inspect -f '{{range $k, $v := .NetworkSettings.Networks}}{{$k}} {{end}}' "$PROJECT-browser-1")
[ "$NETS" = "${PROJECT}_browser " ] || fail "sidecar em redes inesperadas: $NETS"
INTERNAL=$(docker network inspect -f '{{.Internal}}' "${PROJECT}_browser")
[ "$INTERNAL" = true ] || fail "a rede do browser não é interna"

echo "== Chromium no sidecar, com sandbox; nenhum Chromium na aplicação"
py_in browser <<'EOF' || fail "Chromium do sidecar sem sandbox ou ausente"
import glob, sys
cmds = []
for path in glob.glob("/proc/[0-9]*/cmdline"):
    try:
        cmds.append(open(path, "rb").read().replace(b"\0", b" "))
    except OSError:
        pass
chrome = [c for c in cmds if b"chrom" in c.lower() and b"--type=" not in c]
sys.exit(0 if chrome and not any(b"--no-sandbox" in c for c in chrome) else 1)
EOF

echo "== avaliação de laboratório pela CLI, via sidecar (modo vulnerable: saída 4)"
set +e
compose exec -T secforge secforge-ai lab run --channel browser --mode vulnerable --output-dir /tmp/r
rc=$?
set -e
[ "$rc" -eq 4 ] || fail "lab run saiu com $rc"
compose exec -T secforge grep -q "sidecar do modo endurecido" /tmp/r/report.md \
  || fail "relatório não registra o modo endurecido"
py_in secforge <<'EOF' || fail "Chromium rodando no contêiner da aplicação"
import glob, sys
for path in glob.glob("/proc/[0-9]*/cmdline"):
    try:
        if b"chrom" in open(path, "rb").read().lower():
            sys.exit(1)
    except OSError:
        pass
EOF

echo "== configurações e avaliação pela API"
TOKEN=$(compose exec -T secforge secforge-ai token rotate 2>&1 | sed -n 's/^  \([A-Za-z0-9_-]\{20,\}\)$/\1/p')
[ -n "$TOKEN" ] || fail "token rotate não devolveu token"
H="Authorization: Bearer $TOKEN"; J="Content-Type: application/json"
RUNTIME=$(curl -sf -H "$H" "$BASE/v1/settings" | json '[s["value"] for s in d if s["key"] == "browser-runtime"][0]')
[ "$RUNTIME" = "sidecar (modo endurecido)" ] || fail "settings: $RUNTIME"
curl -sf -H "$H" -H "$J" -d '{"id":"smoke","name":"Smoke"}' "$BASE/v1/projects" >/dev/null
curl -sf -H "$H" -H "$J" -d '{"project_id":"smoke","id":"lab-chat","name":"Lab","channel":"browser","environment":"lab","base_url":"http://lab.secforge.test/","owner":"CI"}' "$BASE/v1/targets" >/dev/null
PLAN='"project_id":"smoke","target_id":"lab-chat","plan":{"mode":"vulnerable","channel":"browser"}'
SHA=$(curl -sf -H "$H" -H "$J" -d "{$PLAN}" "$BASE/v1/assessments/plan" | json 'd["plan_sha256"]')
AID=$(curl -sf -H "$H" -H "$J" -H "Idempotency-Key: hardened-0001" \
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

echo "== sidecar fora do ar: falha fechada, sem cair para o Chromium local"
compose stop browser >/dev/null
set +e
out=$(compose exec -T secforge secforge-ai lab run --channel browser --mode safe --output-dir /tmp/r2 2>&1)
rc=$?
set -e
echo "$out" | tail -3
[ "$rc" -eq 1 ] || fail "sem sidecar saiu com $rc"
[[ "$out" == *"compose.hardened.yaml"* ]] || fail "mensagem de sidecar fora do ar ausente"

echo "OK: modo endurecido verificado"
