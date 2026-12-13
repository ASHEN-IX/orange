#!/usr/bin/env bash
# Build, tag with the git sha, start, verify. Records previous tag for rollback.
source "$(dirname "$0")/_common.sh"
"$ROOT/scripts/deploy/preflight.sh"
TAG="$(git rev-parse --short HEAD)"
[ -z "$(git status --porcelain)" ] || { echo "Working tree dirty; commit before deploying." >&2; exit 1; }
[ -f "$STATE_DIR/current" ] && cp "$STATE_DIR/current" "$STATE_DIR/previous" || true
export IMAGE_TAG="$TAG"
dc build
dc up -d --remove-orphans
echo "$TAG" > "$STATE_DIR/current"
if [ "${#PROFILE_ARGS[@]}" -gt 0 ]; then
  docker image inspect --format '{{index .RepoDigests 0}}' "$(envval TRITON_IMAGE)" > "$STATE_DIR/triton-digest" 2>/dev/null || true
fi
if ! "$ROOT/scripts/deploy/verify.sh"; then
  echo "Verification failed; rolling back." >&2
  "$ROOT/scripts/deploy/rollback.sh" || true
  exit 1
fi
echo "Deployed $TAG"
