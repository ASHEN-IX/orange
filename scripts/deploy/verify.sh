#!/usr/bin/env bash
# Post-deploy checks through the public edge. Uses VERIFY_USER/VERIFY_PASS for basic auth.
source "$(dirname "$0")/_common.sh"
BASE="${VERIFY_BASE:-http://127.0.0.1:$(envval PUBLIC_HTTP_PORT)}"; BASE="${BASE/:/:}"
fail=0; chk() { if eval "$2" >/dev/null 2>&1; then echo "ok:   $1"; else echo "FAIL: $1" >&2; fail=1; fi; }
for i in $(seq 1 30); do curl -sf "$BASE/healthz" >/dev/null && break; sleep 2; done
chk "edge /healthz" "curl -sf $BASE/healthz"
chk "unauthenticated request rejected" "[ \"\$(curl -s -o /dev/null -w %{http_code} $BASE/api/v1/models/tasks)\" = 401 ]"
if [ -n "${VERIFY_USER:-}" ]; then
  A="-u $VERIFY_USER:${VERIFY_PASS:-}"
  chk "authenticated API reachable" "curl -sf $A $BASE/api/v1/models/tasks"
  chk "frontend serves" "curl -sf $A $BASE/"
else echo "skip: authenticated checks (set VERIFY_USER/VERIFY_PASS)"; fi
chk "backend container healthy" "[ \"\$(docker inspect -f '{{.State.Health.Status}}' \$(docker compose --env-file $ENV_FILE -f docker-compose.prod.yml ps -q backend))\" = healthy ]"
chk "no service other than nginx publishes ports" "[ \"\$(docker ps --filter label=com.docker.compose.project=cx-pulse --format '{{.Names}} {{.Ports}}' | grep -c '0.0.0.0' )\" -le 1 ]"
[ "$fail" -eq 0 ] && echo "VERIFY PASSED" || { echo "VERIFY FAILED"; exit 1; }
