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
| `src/run_job.sh` | Run one job on Hadoop and append timing to `results/timings.csv` |
| `src/benchmark.sh` | 1 cold + 3 warm runs per tier |
| `src/check_cluster.sh` | Cluster health check; prints block size and replication for the report |
| `src/analyze.py` | Mean/SD, speedup, efficiency, charts |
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
src/run_job.sh s1 100mb 1 warm                         # smoke test
```

Stop: `docker compose down` (data kept). Wipe everything including HDFS: `docker compose down -v`.

### 4.2 Setup 2: one GCP VM (same 5 containers)

1. In the GCP console create ONE Ubuntu 22.04 VM. Disk: 50 GB or more (the 1.5 GB tier, HDFS replicas and the Docker image need space). Check your vCPU quota first (IAM & Admin > Quotas); free-trial accounts are often limited.
2. SSH in, install Docker and get the project onto the VM:

   ```bash
   curl -fsSL https://get.docker.com | sudo sh
   sudo usermod -aG docker $USER && newgrp docker
   git clone <your-repo-url> && cd <repo>      # or: gcloud compute scp --recurse ...
   ```

3. Put `tiers/` on the VM: regenerate it with `make_tiers.py` and check `sha256sum -c SHA256SUMS`, or copy it with `gcloud compute scp`. Always verify the checksums after copying.
4. Start the cluster with limits that match the VM. Example for an 8 vCPU / 32 GB VM: 2 vCPU and 6 GB per worker.

   ```bash
   cd hadoop-docker
   WORKER_CPUS=2 WORKER_MEM=6g NM_MEMORY_MB=4096 docker compose up -d --build
   docker compose exec master bash
   src/check_cluster.sh
   ```

5. Upload the data and benchmark exactly as in 4.1 (setup label `s2`).

Single-worker baseline for speedup (label `s2_1w`): same VM, but start only one worker and use replication 1.

```bash
cd hadoop-docker
docker compose down -v
REPLICATION=1 WORKER_CPUS=2 WORKER_MEM=6g NM_MEMORY_MB=4096 docker compose up -d master worker1
docker compose exec master src/check_cluster.sh 1
```

Re-upload the tiers (the volumes were wiped), then run `src/benchmark.sh s2_1w` from `/work` inside the master.

View the web pages from your laptop through an SSH tunnel (do not open ports to the internet):

```bash
gcloud compute ssh <vm-name> -- -L 9870:localhost:9870 -L 8088:localhost:8088
```

### 4.3 Setup 3: five GCP VMs (1 container per VM)

1. Create 5 identical Ubuntu 22.04 VMs in the SAME zone and the default VPC, so they can reach each other on internal IPs (the default network allows internal traffic). Name them e.g. `hd-master`, `hd-w1` .. `hd-w4`. Pick a machine type so the 5-VM totals are close to Setup 2 (vCPU, RAM) and record both.
2. On EVERY VM install Docker and get the project (same commands as 4.2 step 2).
3. Find the master's internal IP in the console (VM instances > Internal IP), e.g. `10.128.0.2`.
4. Start the containers:

   ```bash
   # on hd-master
   cd <repo>/hadoop-docker && NM_MEMORY_MB=2048 ./run_vm.sh master 10.128.0.2
   # on each of hd-w1 .. hd-w4
   cd <repo>/hadoop-docker && NM_MEMORY_MB=2048 ./run_vm.sh worker 10.128.0.2
   ```

   The first run builds the image on each VM (several minutes). Use the same `NM_MEMORY_MB` and `REPLICATION` on every node.
5. On the master VM: `docker exec -it master bash`, then `cd /work && src/check_cluster.sh` (expect 4 and 4).
6. Put `tiers/` on the master VM, upload to HDFS and benchmark as in 4.1 with label `s3`.
7. Stop the VMs when you are not using them to save student credits.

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
| Job ends in a few seconds with exit 5 | read `results/job_*.log`; check safe mode and whether the output folder already exists |
| `Output directory ... already exists` | run `hdfs dfsadmin -safemode wait`, then rerun |
| Job is unexpectedly slow | stop other containers, check `docker stats`, and give Docker more memory |
| Errors mentioning `\r` | a script has Windows (CRLF) line endings; convert it to LF |
| `hdfs dfs -put` fails with "could only be written to 0 nodes" | datanodes not up yet, or disk full |
| Worker cannot reach master in Setup 3 | VMs in different zones or VPC, or a firewall blocks internal traffic |

## 5. Run the benchmark

Run these inside the master container, from `/work` (the repository root):

```bash
hdfs dfsadmin -safemode wait
src/run_job.sh s1 100mb 1 warm        # single smoke test first
mv results/timings.csv results/timings_smoke.csv   # keep test runs out of the analysis
src/benchmark.sh s1                   # full matrix for one setup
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
src/benchmark.sh s1 100mb             # repeat the whole block for 500mb and 1500mb
```

The restart may not clear the operating system's file cache; state this in the report. In Setup 3, run `docker restart` on each VM instead of `docker compose restart`.

When finished, each setup should have 12 rows with exit code 0 (1 cold and 3 warm for each of the 3 tiers). If you rerun a tier, remove its old rows first.

Setup labels: `s1` laptop, `s2` one GCP VM (4 workers), `s2_1w` one GCP VM with a single worker (speedup baseline), `s3` five GCP VMs. Every run writes `results/timings.csv`, a job log and the output TSV. Because `/work` is the repository root, these files appear in your local `results/` folder (on a VM, in the VM's clone).

Check correctness: outputs from different setups must match for the same tier:

```bash
diff results/out_s1_100mb_1_warm.tsv results/out_s3_100mb_1_warm.tsv && echo identical
```

## 6. Analyse

Results from the GCP VMs live on those VMs. Copy them to one machine, for example:

```bash
gcloud compute scp --recurse <vm-name>:<repo>/results ./results_s2
```

Merge all `timings.csv` files into one (keep a single header line), then from the repository root on your local machine:

```bash
uv sync
uv run python src/analyze.py results/timings.csv --baseline s2_1w --workers s2_1w:1,s2:4,s3:4,s1:4
```

Outputs `results/summary.csv`, `runtime.png`, `speedup.png`, `efficiency.png`.

## 7. Notes for the report

- Spike detection needs global mean and SD, so the job uses ONE reducer (`mapreduce.job.reduces=1`). This serial stage limits scaling (Amdahl's law).
- Small tiers may run slower on 5 VMs because of startup, RPC and network overhead. Report this crossover.
- Report the cold run separately from the 3 warm runs.
- State the replication factor used in each setup (default 2; the `s2_1w` baseline uses 1) because it slightly affects write cost and data locality.
