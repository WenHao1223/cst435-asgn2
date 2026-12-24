#!/usr/bin/env bash
# Local sanity check without Hadoop (the verification pipe from the handoff).
# Usage (from repo root): src/verify.sh data/clean.tsv
set -euo pipefail
# Resolve script directory so mapper/reducer work from repo root.
DIR=$(cd "$(dirname "$0")" && pwd)
# Run mapper and reducer on first 10,000 lines sorted by hour.
head -n 10000 "${1:?clean.tsv}" | python3 "$DIR/mapper.py" | sort | python3 "$DIR/reducer.py"
