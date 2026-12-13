#!/usr/bin/env bash
# Restart the previously deployed image tag (images must still exist locally). No rebuild.
source "$(dirname "$0")/_common.sh"
[ -s "$STATE_DIR/previous" ] || { echo "No previous deployment recorded." >&2; exit 1; }
PREV="$(cat "$STATE_DIR/previous")"
for s in frontend backend; do docker image inspect "cx-pulse-$s:$PREV" >/dev/null || { echo "Image cx-pulse-$s:$PREV missing." >&2; exit 1; }; done
IMAGE_TAG="$PREV" dc up -d --no-build --remove-orphans
echo "$PREV" > "$STATE_DIR/current"; echo "Rolled back to $PREV"
