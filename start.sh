#!/usr/bin/env bash
# PoE Leveling Overlay — Launcher
# Usage: ./start.sh [--scale 0.6] [--opacity 0.85] [--no-gems] ...
set -euo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
GUIDE="$SCRIPT_DIR/my_route.json"
AREAS="$SCRIPT_DIR/poe_leveling/data/areas.json"

export DISPLAY="${DISPLAY:-:0}"

exec python3 "$SCRIPT_DIR/poe_leveling/overlay.py" \
    --guide "$GUIDE" \
    --areas "$AREAS" \
    "$@"
