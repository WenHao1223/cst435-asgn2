#!/usr/bin/env bash
# Local sanity check without Hadoop (the verification pipe from the handoff).
# Usage: ./verify.sh clean.tsv
set -euo pipefail
head -n 10000 "${1:?clean.tsv}" | python3 mapper.py | sort | python3 reducer.py
