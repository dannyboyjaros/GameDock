#!/usr/bin/env sh
# GameDock launcher (macOS / Linux)
set -e
cd "$(dirname "$0")"

if command -v python3 >/dev/null 2>&1; then
    PY=python3
elif command -v python >/dev/null 2>&1; then
    PY=python
else
    echo "Python 3.10+ is required. Install it and try again." >&2
    exit 1
fi

exec "$PY" -m gamedock "$@"
