#!/usr/bin/env bash
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
cd "$ROOT"
ENV_FILE="${ENV_FILE:-.env.production}"
STATE_DIR="$ROOT/.deploy"
mkdir -p "$STATE_DIR"
PROFILE_ARGS=()
if grep -Eq '^TRITON_ENABLED=true' "$ENV_FILE" 2>/dev/null; then PROFILE_ARGS=(--profile triton); fi
dc() { docker compose --env-file "$ENV_FILE" -f docker-compose.prod.yml "${PROFILE_ARGS[@]}" "$@"; }
envval() { grep -E "^$1=" "$ENV_FILE" | head -1 | cut -d= -f2-; }
