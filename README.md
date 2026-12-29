# CST435 Assignment 2: Hourly Web Traffic and Spike Detection (Hadoop Streaming)

Dataset: Kaggle `eliasdabbas/web-server-access-logs`
Job: per-hour requests, bytes, 4xx/5xx errors, plus spike flags (value > mean + 2 SD).

Run all commands from the repository root. Keep code in `src/`; generated files go in `data/`, `tiers/`, and `results/`.

## 1. Files

| File | Purpose |
| --- | --- |
| `src/clean_logs.py` | Raw log -> cleaned TSV (`timestamp_utc, ip, method, path, status, bytes`) |
| `src/make_tiers.py` | Build 100 MB / 500 MB / 1.5 GB tiers with frozen SHA-256 checksums |
| `src/mapper.py`, `src/reducer.py` | Hadoop Streaming job |
| `src/verify.sh` | Local test without Hadoop (mapper \| sort \| reducer) |
| `src/plain_python.py` | Single-process reference implementation; local baseline for comparison with `s1_1w` |
| `src/run_job.sh` | Run one job on Hadoop and append timing to `$RESULTS/timings.csv` (default `results/timings.csv`; set `RESULTS=results/<setup>` per setup) |
| `src/benchmark.sh` | 1 cold + 3 warm runs per tier |
| `src/check_cluster.sh` | Cluster health check; prints block size and replication for the report |
| `src/analyze.py` | Mean/SD, speedup, efficiency, charts |
| `src/plot_speedup.py` | Figure 8.1 of the report: speedup of four workers over one worker in each environment |
| `hadoop-docker/` | `Dockerfile`, `entrypoint.sh`, `docker-compose.yml` (Setups 1 and 2), `run_vm.sh` (Setup 3) |

Requirements:

- **Local machine:** Python 3.8+ and `uv` for cleaning, tiers and analysis. Run `uv sync` to install `matplotlib` from `pyproject.toml`; `uv run` runs the Python scripts inside the project environment.
- **Hadoop nodes:** Docker only. Hadoop, Java and Python 3 are installed inside the container image, so nothing else is installed on the laptop or the VMs.

## 2. Get the dataset from Kaggle

1. Create a free Kaggle account and open <https://www.kaggle.com/datasets/eliasdabbas/web-server-access-logs> and accept any terms.
2. Install the CLI: `uv tool install kaggle`
3. Create an API token: Kaggle > Settings > API > Create New Token. Follow the on-page instructions for your CLI version:
   - Older flow: a `kaggle.json` file downloads. Move it to `~/.kaggle/kaggle.json` and run `chmod 600 ~/.kaggle/kaggle.json`. On Windows use `C:\Users\<you>\.kaggle\`.
   - Newer flow: the token is shown as a string. Set it as the environment variable the page tells you to (e.g. `KAGGLE_API_TOKEN`).
4. Download and unzip:

   ```bash
   mkdir -p data && cd data
   kaggle datasets download -d eliasdabbas/web-server-access-logs --unzip
   ls -lh          # note the log file name(s) and size
   cd ..
   ```

   No CLI? Download the zip from the dataset page in your browser and unzip into `data/`.
5. Check the format: `head -3 data/<logfile>`. The scripts expect Apache/Nginx combined format:
   `IP - - [22/Jan/2019:03:56:14 +0330] "GET /path HTTP/1.1" 200 30577 "-" "UA"`
   If yours differs, edit `LINE_RE` in `src/clean_logs.py`.

## 3. Clean and build tiers

```bash
uv run python src/clean_logs.py data/access.log data/clean.tsv --quarantine data/bad_lines.log
# prints read / kept / dropped counts (put these in the report)

src/verify.sh data/clean.tsv                               # local sanity check, prints hourly rows

uv run python src/make_tiers.py data/clean.tsv tiers/      # 100mb, 500mb, 1500mb + SHA256SUMS
cd tiers && sha256sum -c SHA256SUMS && cd ..               # run on every machine after copying
```

If `data/clean.tsv` is smaller than a tier, `src/make_tiers.py` replays it with timestamps shifted by 60 days per pass (deterministic). State this in the report.

## 4. Hadoop cluster (1 master + 4 workers, same layout in all 3 setups)

`hadoop-docker/` builds ONE image (Ubuntu, Java 11, Python 3, Hadoop 3.3.6). The container role (`master` or `worker`) is chosen by an environment variable, so the same image runs on the laptop, on one GCP VM, and on five GCP VMs. The repository root is mounted at `/work` inside the master container, so `tiers/`, `src/` and `results/` are all visible there.

| Setup label | Host machine(s) | Containers | Masters | Workers | Description |
| --- | --- | --- | --- | --- | --- |
| `s1` | Laptop | 5 | 1 | 4 | Full cluster on laptop: `master` + `worker1`..`worker4` containers |
| `s1_1w` | Laptop | 2 | 1 | 1 | Laptop single-worker baseline: `master` + `worker1` only |
| `s2` | One GCP VM | 5 | 1 | 4 | Full cluster inside one GCP VM: `master` + `worker1`..`worker4` containers |
| `s2_1w` | One GCP VM | 2 | 1 | 1 | Cloud single-worker baseline: `master` + `worker1` only |
| `s3` | Five GCP VMs | 5 (1 per VM) | 1 | 4 | Distributed cluster: `master` container on `hd-master`, `worker` container on each of `hd-w1`..`hd-w4` |

Do Setup 1 first. If a container fails to start, check `docker compose logs master` or `docker logs worker1` before changing anything.

### 4.1 Setup 1: laptop (5 containers)

Install Docker Desktop (Windows/Mac) or Docker Engine with the compose plugin (Linux). Give Docker at least 8 GB RAM. On Linux or Mac use Docker Desktop > Settings > Resources. On Windows with the WSL 2 backend, set the limit in `C:\Users\<you>\.wslconfig` instead.

Example for a laptop with 16 GB RAM and more than 8 logical processors (lower the values on smaller machines):

```ini
[wsl2]
memory=10GB
processors=8

[experimental]
autoMemoryReclaim=disabled
sparseVhd=true
```

To apply it, quit Docker Desktop, run `wsl --shutdown` in PowerShell, then reopen Docker Desktop. `docker info` shows the CPUs and total memory Docker now has.

Stop unrelated containers before running jobs (check with `docker ps`). They share Docker's memory, and in our testing a 100 MB job took about 303 s while other stacks were running and about 32 s in a later run.

```bash
cd hadoop-docker
docker compose build            # first time only, downloads Hadoop (~700 MB), takes several minutes
docker compose up -d            # starts master, worker1..worker4
docker compose ps               # all 5 should be "running"
docker compose exec master bash # open a shell on the master (starts in /work = repo root)
```

Inside the master shell:

```bash
hdfs dfsadmin -safemode wait    # HDFS is read-only until safe mode is OFF
src/check_cluster.sh            # wait 30-60 s after "up"; expect "CLUSTER OK"
```

Web pages from your laptop browser: HDFS <http://localhost:9870> and YARN <http://localhost:8088>

Upload the data (still on the master; `tiers/` must exist from section 3):

```bash
for T in 100mb 500mb 1500mb; do
  hdfs dfs -mkdir -p /user/hadoop/input/$T
  hdfs dfs -put -f tiers/$T.tsv /user/hadoop/input/$T/ || break
done
hdfs dfs -ls -R /user/hadoop/input                    # sizes must match: ls -l tiers/*.tsv
hdfs fsck /user/hadoop/input/1500mb -files -blocks    # shows the block split (12 blocks of 128 MB)
RESULTS=results/s1 src/run_job.sh s1 100mb 1 warm       # smoke test
```

Stop: `docker compose down` (data kept). Wipe everything including HDFS: `docker compose down -v`.

### 4.2 Setup 2: one GCP VM (same 5 containers)

Install the [Google Cloud CLI](https://cloud.google.com/sdk/docs/install) on the laptop. Commit and push the repository first, because the VMs clone it. Free-trial accounts have limited vCPU quotas that cannot be raised without upgrading, so check before creating VMs.

**Laptop shell, repository root.** Replace the two placeholders:

```bash
gcloud auth login
gcloud config set project <your-project-id>
gcloud services enable compute.googleapis.com

export ZONE=asia-southeast1-b
gcloud compute project-info describe | grep -B1 -A1 CPUS_ALL_REGIONS
gcloud compute regions describe ${ZONE%-*} | grep -B1 -A1 "metric: CPUS$"

gcloud compute instances create hd-single --zone $ZONE \
  --machine-type e2-standard-8 --boot-disk-size 50GB \
  --image-family ubuntu-2204-lts --image-project ubuntu-os-cloud

# wait about a minute for the VM to boot
gcloud compute ssh hd-single --zone $ZONE --command \
  'curl -fsSL https://get.docker.com | sudo sh && sudo usermod -aG docker $USER'

# a private repository needs a token in the URL or a copy with gcloud compute scp
gcloud compute ssh hd-single --zone $ZONE --command \
  'git clone <your-repo-url> cst435-asgn2'

gcloud compute scp --zone $ZONE tiers/*.tsv hd-single:cst435-asgn2/tiers/

gcloud compute ssh hd-single --zone $ZONE     # log in to the VM
```

**VM shell:**

```bash
cd ~/cst435-asgn2
sed -i 's/\r$//' src/*.sh hadoop-docker/*.sh tiers/SHA256SUMS   # remove Windows line endings
chmod +x src/*.sh hadoop-docker/*.sh
rm -f results/s2/timings.csv results/s2_1w/timings.csv   # drop rows that came with the clone
(cd tiers && sha256sum -c SHA256SUMS)

tmux                            # keeps runs alive if SSH drops; reconnect with: tmux attach
cd hadoop-docker
WORKER_CPUS=2 WORKER_MEM=6g NM_MEMORY_MB=4096 docker compose up -d --build
docker compose exec master bash
```

**Master shell** (wait 30 to 60 s after `up`):

```bash
hdfs dfsadmin -safemode wait
src/check_cluster.sh

for T in 100mb 500mb 1500mb; do
  hdfs dfs -mkdir -p /user/hadoop/input/$T
  hdfs dfs -put -f tiers/$T.tsv /user/hadoop/input/$T/ || break
done

RESULTS=results/s2 src/benchmark.sh s2
exit
```

**VM shell**, single-worker baseline (label `s2_1w`). `down -v` wipes HDFS, so the data is uploaded again:

```bash
docker compose down -v
REPLICATION=1 WORKER_CPUS=2 WORKER_MEM=6g NM_MEMORY_MB=4096 docker compose up -d master worker1
docker compose exec master bash
```

**Master shell:**

```bash
hdfs dfsadmin -safemode wait
src/check_cluster.sh 1

for T in 100mb 500mb 1500mb; do
  hdfs dfs -mkdir -p /user/hadoop/input/$T
  hdfs dfs -put -f tiers/$T.tsv /user/hadoop/input/$T/ || break
done

RESULTS=results/s2_1w src/benchmark.sh s2_1w
exit
```

**Laptop shell**, to view the web pages (optional, keep it open while browsing):

```bash
gcloud compute ssh hd-single --zone $ZONE -- -L 9870:localhost:9870 -L 8088:localhost:8088
```

**Laptop shell**, after all runs: download the results, then delete the VM to save credit and free quota.

```bash
gcloud compute scp --recurse --zone $ZONE \
  hd-single:cst435-asgn2/results/s2 hd-single:cst435-asgn2/results/s2_1w results/
ls results/s2 results/s2_1w     # confirm the files arrived before deleting
gcloud compute instances delete hd-single --zone $ZONE
```

### 4.3 Setup 3: five GCP VMs (1 container per VM)

This uses 10 vCPUs in total (5 x `e2-standard-2`). Delete the Setup 2 VM first. The four workers have the same total vCPU and RAM as the Setup 2 VM (8 vCPU, 32 GB); the master is extra. Record this difference.

**Laptop shell, repository root:**

```bash
export ZONE=asia-southeast1-b
export VMS="hd-master hd-w1 hd-w2 hd-w3 hd-w4"

gcloud compute instances create $VMS --zone $ZONE \
  --machine-type e2-standard-2 --boot-disk-size 50GB \
  --image-family ubuntu-2204-lts --image-project ubuntu-os-cloud

# wait about a minute, then set up every VM
for V in $VMS; do
  gcloud compute ssh $V --zone $ZONE --command \
    'curl -fsSL https://get.docker.com | sudo sh &&
     git clone <your-repo-url> cst435-asgn2 &&
     sed -i "s/\r$//" cst435-asgn2/src/*.sh cst435-asgn2/hadoop-docker/*.sh cst435-asgn2/tiers/SHA256SUMS &&
     chmod +x cst435-asgn2/src/*.sh cst435-asgn2/hadoop-docker/*.sh'
done

export MASTER_IP=$(gcloud compute instances describe hd-master --zone $ZONE \
  --format='get(networkInterfaces[0].networkIP)')
echo $MASTER_IP

# copy the data to the master only
gcloud compute scp --zone $ZONE tiers/*.tsv hd-master:cst435-asgn2/tiers/

# start the master first, then the workers (each builds the image on first run)
gcloud compute ssh hd-master --zone $ZONE --command \
  "cd cst435-asgn2/hadoop-docker && sudo NM_MEMORY_MB=4096 ./run_vm.sh master $MASTER_IP"

for V in hd-w1 hd-w2 hd-w3 hd-w4; do
  gcloud compute ssh $V --zone $ZONE --command \
    "cd cst435-asgn2/hadoop-docker && sudo NM_MEMORY_MB=4096 ./run_vm.sh worker $MASTER_IP"
done

gcloud compute ssh hd-master --zone $ZONE     # log in to the master VM
```

**Master VM shell:**

```bash
cd ~/cst435-asgn2
rm -f results/s3/timings.csv
(cd tiers && sha256sum -c SHA256SUMS)
tmux
sudo docker exec -it master bash
```

**Master container shell:**

```bash
cd /work
hdfs dfsadmin -safemode wait
src/check_cluster.sh            # expect 4 and 4

for T in 100mb 500mb 1500mb; do
  hdfs dfs -mkdir -p /user/hadoop/input/$T
  hdfs dfs -put -f tiers/$T.tsv /user/hadoop/input/$T/ || break
done

RESULTS=results/s3 src/benchmark.sh s3
exit
```

**Laptop shell:**

```bash
gcloud compute scp --recurse --zone $ZONE hd-master:cst435-asgn2/results/s3 results/
ls results/s3
gcloud compute instances delete $VMS --zone $ZONE
```

To pause instead of deleting, use `gcloud compute instances stop $VMS --zone $ZONE`. Disks still cost credit while stopped.

### 4.4 What to record for the report (every setup)

`src/check_cluster.sh` prints block size and replication. Also write down: machine type, vCPU and RAM per node, cluster totals, worker count, `NM_MEMORY_MB`, and the exact `docker compose` or `run_vm.sh` command used.

### 4.5 Troubleshooting

| Problem | Check |
| --- | --- |
| `check_cluster.sh` shows fewer than 4 nodes | wait a minute; `docker logs worker1` (Setups 1 and 2) or `docker logs worker` (Setup 3) |
| Job stuck at "ACCEPTED" | YARN has no free memory: raise `NM_MEMORY_MB` or `WORKER_MEM`, then restart |
| Container killed or exits | not enough RAM given to Docker; lower `NM_MEMORY_MB` |
| `Name node is in safe mode` | run `hdfs dfsadmin -safemode wait`, then retry |
| `._COPYING_` file left in HDFS | an upload was interrupted; delete that file and upload again |
| Job ends in a few seconds with exit 5 | read `results/<setup>/job_*.log`; check safe mode and whether the output folder already exists |
| `Output directory ... already exists` | run `hdfs dfsadmin -safemode wait`, then rerun |
| Job is unexpectedly slow | stop other containers, check `docker stats`, and give Docker more memory |
| Errors mentioning `\r` | a script has Windows (CRLF) line endings; convert it to LF |
| `hdfs dfs -put` fails with "could only be written to 0 nodes" | datanodes not up yet, or disk full |
| Worker cannot reach master in Setup 3 | VMs in different zones or VPC, or a firewall blocks internal traffic |

## 5. Run the benchmark

Run these inside the master container, from `/work` (the repository root):

```bash
hdfs dfsadmin -safemode wait
RESULTS=results/s1 src/run_job.sh s1 100mb 1 warm   # single smoke test first
mv results/s1/timings.csv results/s1/timings_smoke.csv   # keep test runs out of the analysis
RESULTS=results/s1 src/benchmark.sh s1              # full matrix for one setup
```

Before benchmarking:

- Move test timings aside as shown above. `benchmark.sh` reuses trial numbers, and `analyze.py` averages every successful warm row. Choose a new file name if `timings_smoke.csv` already holds data you want.
- Use the same memory and processor settings for all tiers. If you change them, rerun every tier.
- Keep the laptop plugged in, awake and free of other heavy programs.

`benchmark.sh` does not restart the cluster or clear caches, so its `cold` run is only the first run of a batch. For a colder first run, run one tier at a time and restart before each:

```bash
# host shell, in hadoop-docker/
docker compose restart
docker compose exec master bash

# master shell
hdfs dfsadmin -safemode wait
src/check_cluster.sh                  # retry until CLUSTER OK
RESULTS=results/s1 src/benchmark.sh s1 100mb   # repeat the whole block for 500mb and 1500mb
```

The restart may not clear the operating system's file cache; state this in the report. In Setup 3, run `docker restart` on each VM instead of `docker compose restart`.

When finished, each setup should have 12 rows with exit code 0 (1 cold and 3 warm for each of the 3 tiers). If you rerun a tier, remove its old rows first.

Setup labels: `s1` laptop, `s1_1w` laptop with a single worker, `s2` one GCP VM (4 workers), `s2_1w` one GCP VM with a single worker (speedup baseline), `s3` five GCP VMs, `s3_1w` five GCP VMs with a single worker (speedup baseline). Each setup has its own `results/<setup>/` folder (`timings.csv`, job logs, output TSVs); pass `RESULTS=results/<setup>` as shown above. Because `/work` is the repository root, these files appear in your local `results/` folder (on a VM, in the VM's clone).

Check correctness: outputs from different setups must match for the same tier:

```bash
diff results/s1/out_s1_100mb_1_warm.tsv results/s3/out_s3_100mb_1_warm.tsv && echo identical
```

### 5.1 Baselines

Run these after `s1`, with the same laptop settings.

**Single worker (`s1_1w`)**, needed to calculate the laptop speedup. **Host shell, in `hadoop-docker/`** (`down -v` wipes HDFS):

```bash
docker compose down -v
REPLICATION=1 docker compose up -d master worker1
docker compose exec master bash
```

**Master shell:**

```bash
hdfs dfsadmin -safemode wait
src/check_cluster.sh 1

for T in 100mb 500mb 1500mb; do
  hdfs dfs -mkdir -p /user/hadoop/input/$T
  hdfs dfs -put -f tiers/$T.tsv /user/hadoop/input/$T/ || break
done

RESULTS=results/s1_1w src/benchmark.sh s1_1w
```

**Plain Python (`plain`)**, optional local baseline. Runs the single-process reference script on the laptop, outside Docker and Hadoop, to show how much overhead Hadoop adds and to compare against `s1_1w`. From the repository root:

```bash
set -o pipefail
mkdir -p results/plain
CSV=results/plain/timings.csv
[ -f "$CSV" ] || echo "setup,tier,trial,run_type,seconds,exit_code,map_tasks,reduce_tasks,map_input_records" > "$CSV"
for T in 100mb 500mb 1500mb; do
  for N in 0 1 2 3; do
    KIND=warm; [ $N -eq 0 ] && KIND=cold
    OUT=results/plain/out_plain_${T}_${N}_${KIND}.tsv
    START=$(date +%s.%N)
    uv run py src/plain_python.py tiers/$T.tsv > $OUT
    RC=$?
    SECS=$(awk -v s=$START -v e=$(date +%s.%N) 'BEGIN{printf "%.2f", e-s}')
    echo "plain,$T,$N,$KIND,$SECS,$RC,NA,NA,NA" >> "$CSV"
    echo "$T trial $N: ${SECS}s (exit $RC)"
  done
  cmp results/plain/out_plain_${T}_1_warm.tsv results/s1/out_s1_${T}_1_warm.tsv && echo "$T output matches"
done
set +o pipefail
```

For a quick correctness check on the cleaned file: `python3 src/plain_python.py data/clean.tsv > out.tsv`. The script also prints elapsed time to stderr.

The plain Python run is single-process on the laptop host (not CPU-limited by Docker), while `s1_1w` uses a Hadoop cluster with one worker. State this when comparing them.

## 6. Analyse

All setup outputs live under `results/<setup>/`: `plain`, `s1`, `s1_1w`, `s2`, `s2_1w`, `s3`, `s3_1w`. Each folder has a `timings.csv`. Run this on the laptop from the repository root. Laptop and cloud results are analysed separately; cloud uses `s2_1w` as baseline. `analyze.py` uses only successful warm rows (exit code 0), so cold runs and failed rows do not affect mean/SD. All analysis outputs go under `results/analyse/`.

```bash
uv sync
mkdir -p results/analyse
awk 'FNR==1 && NR!=1 {next} 1' \
  results/s1/timings.csv results/s1_1w/timings.csv results/plain/timings.csv \
  results/s2/timings.csv results/s2_1w/timings.csv results/s3/timings.csv \
  > results/analyse/all_timings.csv

# laptop
awk -F, 'NR==1 || $1=="s1" || $1=="s1_1w" || $1=="plain"' results/analyse/all_timings.csv > results/analyse/laptop.csv
uv run python src/analyze.py results/analyse/laptop.csv --baseline s1_1w --workers s1_1w:1,s1:4,plain:1 --out results/analyse/summary_laptop.csv
mkdir -p results/analyse/laptop && mv results/*.png results/analyse/laptop/

# cloud
awk -F, 'NR==1 || $1=="s2_1w" || $1=="s2" || $1=="s3"' results/analyse/all_timings.csv > results/analyse/cloud.csv
uv run python src/analyze.py results/analyse/cloud.csv --baseline s2_1w --workers s2_1w:1,s2:4,s3:4 --out results/analyse/summary_cloud.csv
mkdir -p results/analyse/cloud && mv results/*.png results/analyse/cloud/
```

`analyze.py` always writes `results/runtime.png`, `results/speedup.png` and `results/efficiency.png`; move them after each block before running the next block, otherwise charts are overwritten.

`results/s3_1w/timings.csv` is also present if you want a five-VM single-worker comparison; the laptop/cloud blocks above do not include it.

For the laptop only, omit the cloud block and use only `results/s1/timings.csv`, `results/s1_1w/timings.csv` and (if run) `results/plain/timings.csv` in the first `awk` command. Omit `results/plain/timings.csv` if you skipped the plain Python baseline.

To draw Figure 8.1 of the report (speedup of four workers over one worker), run:

```bash
uv run python src/plot_speedup.py
```

It reads `results/<setup>/timings.csv` directly and saves `results/analyse/figure_8_1.png`. Each environment uses its own single-worker baseline (`s1_1w`, `s2_1w`, `s3_1w`), so all six Hadoop setups must have results.

## 7. Notes for the report

- Spike detection needs global mean and SD, so the job uses ONE reducer (`mapreduce.job.reduces=1`). This serial stage limits scaling (Amdahl's law).
- Small tiers may run slower on 5 VMs because of startup, RPC and network overhead. Report this crossover.
- Report the cold run separately from the 3 warm runs.
- Compare the single-process `plain` baseline with `s1_1w` to quantify Hadoop overhead; `plain` runs on the laptop host without Docker CPU limits.
- State the replication factor used in each setup (default 2; the `s2_1w` baseline uses 1) because it slightly affects write cost and data locality.
