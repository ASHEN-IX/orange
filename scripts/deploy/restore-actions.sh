#!/usr/bin/env bash
# Restore a backup into the state volume. Stops the backend, keeps the replaced DB as .pre-restore.
source "$(dirname "$0")/_common.sh"
SRC="${1:?usage: restore-actions.sh <backup.sqlite>}"
[ -f "$SRC" ] || { echo "Not found: $SRC" >&2; exit 1; }
[ -f "$SRC.sha256" ] && (cd "$(dirname "$SRC")" && sha256sum -c "$(basename "$SRC").sha256")
python3 -c "import sqlite3,sys; c=sqlite3.connect(sys.argv[1]); assert c.execute('pragma integrity_check').fetchone()[0]=='ok'" "$SRC"
read -r -p "Restore $SRC over live actions DB? [y/N] " a; [ "$a" = y ] || exit 1
dc stop backend
VOL="$(docker volume ls -q | grep -E 'cx-pulse_cxp-state$')"
docker run --rm -u 10001 -v "$VOL:/state" -v "$(realpath "$SRC"):/in.sqlite:ro" python:3.12-slim \
  sh -c 'cp -f /state/actions.sqlite /state/actions.sqlite.pre-restore 2>/dev/null || true; cp /in.sqlite /state/actions.sqlite; rm -f /state/actions.sqlite-wal /state/actions.sqlite-shm'
dc start backend; echo "Restored."
