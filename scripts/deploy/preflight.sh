#!/usr/bin/env bash
# Validates the host and env file before deploying. Exits non-zero on any problem.
source "$(dirname "$0")/_common.sh"
fail=0; bad() { echo "FAIL: $*" >&2; fail=1; }; ok() { echo "ok:   $*"; }
command -v docker >/dev/null && ok "docker present" || bad "docker missing"
docker compose version >/dev/null 2>&1 && ok "docker compose present" || bad "docker compose plugin missing"
[ -f "$ENV_FILE" ] && ok "$ENV_FILE exists" || { bad "$ENV_FILE missing (copy .env.production.example)"; exit 1; }
[ "$(stat -c %a "$ENV_FILE")" -le 600 ] && ok "env file permissions" || bad "chmod 600 $ENV_FILE"
tok="$(envval API_ACCESS_TOKEN)"; [ "${#tok}" -ge 24 ] && ok "API_ACCESS_TOKEN length" || bad "API_ACCESS_TOKEN must be >= 24 chars"
[ -n "$(envval CORS_ORIGINS)" ] && ok "CORS_ORIGINS set" || bad "CORS_ORIGINS empty"
[ "$(envval CORS_ORIGINS)" = "*" ] && bad "CORS_ORIGINS wildcard" || true
ht="$(envval HTPASSWD_FILE)"; [ -s "$ht" ] && ok "htpasswd file" || bad "HTPASSWD_FILE missing or empty"
if [ "$(envval COPILOT_MODE)" = "bedrock" ]; then
  [ -n "$(envval BEDROCK_MODEL_ID)" ] && ok "BEDROCK_MODEL_ID set" || bad "COPILOT_MODE=bedrock needs BEDROCK_MODEL_ID (no default is assumed)"
  [ -n "$(envval BEDROCK_REGION)" ] || bad "BEDROCK_REGION required for bedrock"
fi
if [ "$(envval NGINX_CONF)" = "tls" ]; then
  [ "$(envval SERVER_NAME)" != "_" ] && ok "SERVER_NAME set" || bad "tls needs SERVER_NAME"
fi
for t in CHURN_PREDICTION CONTACT_TYPOLOGY; do
  if [ "$(envval ${t}_PROVIDER)" = "triton" ]; then
    [ "$(envval TRITON_ENABLED)" = "true" ] || bad "$t=triton needs TRITON_ENABLED=true"
    m="$(envval ${t}_MANIFEST)"; [ -f "model_repository/$m" ] && ok "$t manifest present" || bad "$t manifest model_repository/$m not found"
  fi
done
avail=$(df --output=avail -BG . | tail -1 | tr -dc 0-9); [ "$avail" -ge 5 ] && ok "disk ${avail}G free" || bad "less than 5G free"
dc config -q 2>/dev/null && ok "compose config valid" || bad "compose config invalid"
[ "$fail" -eq 0 ] && echo "PREFLIGHT PASSED" || { echo "PREFLIGHT FAILED"; exit 1; }
