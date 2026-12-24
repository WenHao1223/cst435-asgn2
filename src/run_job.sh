#!/usr/bin/env bash
# Run the hourly traffic job on Hadoop Streaming and log wall-clock time.
# Usage (from repo root): src/run_job.sh <setup: s1|s2|s3> <tier: 100mb|500mb|1500mb> <trial> [warm|cold]
set -euo pipefail

# Resolve repo root, run arguments, and HDFS/results paths.
ROOT=$(cd "$(dirname "$0")/.." && pwd)
SETUP=${1:?setup}; TIER=${2:?tier}; TRIAL=${3:?trial}; RUNTYPE=${4:-warm}
HDFS_IN=${HDFS_IN:-/user/hadoop/input/$TIER}
HDFS_OUT=/user/hadoop/output/${SETUP}_${TIER}_${TRIAL}_${RUNTYPE}
RESULTS=${RESULTS:-$ROOT/results}
STREAMING_JAR=$(ls "$HADOOP_HOME"/share/hadoop/tools/lib/hadoop-streaming-*.jar | head -n1)

# Prepare results directory and timing CSV header.
mkdir -p "$RESULTS"
LOG="$RESULTS/job_${SETUP}_${TIER}_${TRIAL}_${RUNTYPE}.log"
CSV="$RESULTS/timings.csv"
[ -f "$CSV" ] || echo "setup,tier,trial,run_type,seconds,exit_code,map_tasks,reduce_tasks,map_input_records" > "$CSV"

# Wait for HDFS to leave safe mode before running the job.
hdfs dfsadmin -safemode wait >/dev/null

# Clear any previous HDFS output for this run label.
hdfs dfs -rm -r -f -skipTrash "$HDFS_OUT" >/dev/null 2>&1 || true

# Run the Hadoop Streaming job and measure wall-clock time.
START=$(date +%s.%N)
set +e
hadoop jar "$STREAMING_JAR" \
  -D mapreduce.job.reduces=1 \
  -D mapreduce.job.name="traffic_${SETUP}_${TIER}_${TRIAL}" \
  -files "$ROOT/src/mapper.py,$ROOT/src/reducer.py" \
  -mapper "python3 mapper.py" \
  -reducer "python3 reducer.py" \
  -input "$HDFS_IN" \
  -output "$HDFS_OUT" > "$LOG" 2>&1
RC=$?
set -e
END=$(date +%s.%N)
SECS=$(awk -v s="$START" -v e="$END" 'BEGIN{printf "%.2f", e-s}')

# Extract task counters from the Hadoop job log.
grab() { grep -m1 "$1" "$LOG" | sed 's/.*=//' || true; }
MAPS=$(grab "Launched map tasks"); REDS=$(grab "Launched reduce tasks")
RECS=$(grab "Map input records")

# Append timing row and fetch output TSV only when the job succeeds.
echo "$SETUP,$TIER,$TRIAL,$RUNTYPE,$SECS,$RC,${MAPS:-NA},${REDS:-NA},${RECS:-NA}" >> "$CSV"
[ "$RC" -eq 0 ] && hdfs dfs -cat "$HDFS_OUT"/part-* > "$RESULTS/out_${SETUP}_${TIER}_${TRIAL}_${RUNTYPE}.tsv"
echo "done: ${SECS}s (exit $RC), log: $LOG"
exit "$RC"
