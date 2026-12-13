#!/usr/bin/env bash
# Consistent online backup of the actions SQLite DB using the sqlite3 backup API.
source "$(dirname "$0")/_common.sh"
OUT="${1:-$ROOT/backups}"; mkdir -p "$OUT"; chmod 700 "$OUT"
STAMP="$(date -u +%Y%m%dT%H%M%SZ)"; DEST="$OUT/actions-$STAMP.sqlite"
# Stream the backup over stdout (the container root FS is read-only; /tmp is tmpfs).
dc exec -T backend python - > "$DEST" <<'PY'
import os, sqlite3, sys, tempfile
src = sqlite3.connect("file:/app/data/state/actions.sqlite?mode=ro", uri=True)
with tempfile.TemporaryDirectory() as d:
    path = os.path.join(d, "b.sqlite")
    dst = sqlite3.connect(path); src.backup(dst); dst.close(); src.close()
    sys.stdout.buffer.write(open(path, "rb").read())
PY
chmod 600 "$DEST"; sha256sum "$DEST" > "$DEST.sha256"; echo "Backup: $DEST"
