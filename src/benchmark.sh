#!/usr/bin/env bash
# Run 1 cold + 3 warm trials for every tier already uploaded to HDFS.
# Usage (from repo root): src/benchmark.sh <setup-label> [tiers...]
# Example: src/benchmark.sh s3 100mb 500mb 1500mb
set -uo pipefail
# Resolve repo root and parse setup/tier arguments.
ROOT=$(cd "$(dirname "$0")/.." && pwd)
SETUP=${1:?setup label, e.g. s1, s2, s2_1w, s3}; shift
TIERS=("$@"); [ ${#TIERS[@]} -eq 0 ] && TIERS=(100mb 500mb 1500mb)

# Run one cold trial and three warm trials per tier.
for T in "${TIERS[@]}"; do
  "$ROOT/src/run_job.sh" "$SETUP" "$T" 0 cold
  for N in 1 2 3; do "$ROOT/src/run_job.sh" "$SETUP" "$T" "$N" warm; done
done
echo "All runs finished. See results/timings.csv"
