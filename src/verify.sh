#!/usr/bin/env bash
# Local sanity check without Hadoop (the verification pipe from the handoff).
# Usage (from repo root): src/verify.sh data/clean.tsv
set -euo pipefail
DIR=$(cd "$(dirname "$0")" && pwd)
head -n 10000 "${1:?clean.tsv}" | python3 "$DIR/mapper.py" | sort | python3 "$DIR/reducer.py"
