#!/usr/bin/env bash
# Setup 3: run ONE container on this VM (host networking, GCP internal IPs).
#   Master VM : ./run_vm.sh master <MASTER_INTERNAL_IP>
#   Worker VM : ./run_vm.sh worker <MASTER_INTERNAL_IP>
# Env overrides: REPLICATION, NM_MEMORY_MB, NM_VCORES
set -euo pipefail
ROLE=${1:?master|worker}; MASTER_IP=${2:?master internal ip}
MY_IP=$(hostname -I | awk '{print $1}')
HERE=$(cd "$(dirname "$0")" && pwd)

docker image inspect cst435-hadoop:3.3.6 >/dev/null 2>&1 || docker build -t cst435-hadoop:3.3.6 "$HERE"
docker rm -f "$ROLE" >/dev/null 2>&1 || true
sudo mkdir -p /srv/hdfs-data

docker run -d --name "$ROLE" --network host --restart unless-stopped \
  -e ROLE="$ROLE" -e MASTER_HOST="$MASTER_IP" -e NODE_IP="$MY_IP" \
  -e REPLICATION="${REPLICATION:-2}" \
  -e NM_MEMORY_MB="${NM_MEMORY_MB:-2048}" -e NM_VCORES="${NM_VCORES:-2}" \
  -v /srv/hdfs-data:/data -v "$HERE/..":/work \
  cst435-hadoop:3.3.6
echo "$ROLE container started on $MY_IP (master = $MASTER_IP)"
