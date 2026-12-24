# CST435 Assignment 2: Hourly Web Traffic and Spike Detection (Hadoop Streaming)

Dataset: Kaggle `eliasdabbas/web-server-access-logs`
Job: per-hour requests, bytes, 4xx/5xx errors, plus spike flags (value > mean + 2 SD).

## 1. Files

| File | Purpose |
| --- | --- |
| `clean_logs.py` | Raw log -> cleaned TSV (`timestamp_utc, ip, method, path, status, bytes`) |
| `make_tiers.py` | Build 100 MB / 500 MB / 1.5 GB tiers with frozen SHA-256 checksums |
| `mapper.py`, `reducer.py` | Hadoop Streaming job |
| `verify.sh` | Local test without Hadoop (mapper \| sort \| reducer) |
| `run_job.sh` | Run one job on Hadoop and append timing to `results/timings.csv` |
| `benchmark.sh` | 1 cold + 3 warm runs per tier |
| `analyze.py` | Mean/SD, speedup, efficiency, charts |

Requirements: Python 3.8+ on every Hadoop node (the mapper and reducer run there). For local analysis, run `uv sync` to install `matplotlib` from `pyproject.toml`.

## 2. Get the dataset from Kaggle

1. Create a free Kaggle account and open <https://www.kaggle.com/datasets/eliasdabbas/web-server-access-logs> and accept any terms.
2. Install the CLI: `pip install kaggle`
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
   If yours differs, edit `LINE_RE` in `clean_logs.py`.

## 3. Clean and build tiers

```bash
uv run python clean_logs.py data/access.log clean.tsv --quarantine bad_lines.log
# prints read / kept / dropped counts (put these in the report)

./verify.sh clean.tsv          # local sanity check, prints hourly rows

uv run python make_tiers.py clean.tsv tiers/      # 100mb, 500mb, 1500mb + SHA256SUMS
cd tiers && sha256sum -c SHA256SUMS && cd ..      # run on every machine after copying
```

If `clean.tsv` is smaller than a tier, `make_tiers.py` replays it with timestamps shifted by 60 days per pass (deterministic). State this in the report.

## 4. Hadoop cluster (all 3 setups: 1 master + 4 workers)

Setup this yourselves (Infra Lead). Required facts for every setup:

- Hadoop 3.x with HDFS and YARN running, `HADOOP_HOME` set on the master, Python 3 present in every worker container.
- Check health before benchmarking: `hdfs dfsadmin -report` (expect 4 live datanodes) and `yarn node -list` (expect 4 nodemanagers).
- Record per-node and total vCPU/RAM, block size (default 128 MB) and replication factor in the report.

Upload data (on the master):

```bash
for T in 100mb 500mb 1500mb; do
  hdfs dfs -mkdir -p /user/hadoop/input/$T
  hdfs dfs -put tiers/$T.tsv /user/hadoop/input/$T/
done
hdfs fsck /user/hadoop/input/1500mb -files -blocks    # shows block split
```

## 5. Run the benchmark

Copy this folder to the master, then:

```bash
./run_job.sh s1 100mb 1 warm        # single smoke test first
./benchmark.sh s1                   # full matrix for one setup
```

Setup labels: `s1` laptop, `s2` one GCP VM (4 workers), `s2_1w` one GCP VM with a single worker (speedup baseline), `s3` five GCP VMs. Every run writes `results/timings.csv`, a job log and the output TSV.

Check correctness: outputs from different setups must match for the same tier:

```bash
diff results/out_s1_100mb_1_warm.tsv results/out_s3_100mb_1_warm.tsv && echo identical
```

## 6. Analyse

Collect all `timings.csv` rows into one file, then:

```bash
uv sync
uv run python analyze.py results/timings.csv --baseline s2_1w --workers s2_1w:1,s2:4,s3:4,s1:4
```

Outputs `results/summary.csv`, `runtime.png`, `speedup.png`, `efficiency.png`.

## 7. Notes for the report

- Spike detection needs global mean and SD, so the job uses ONE reducer (`mapreduce.job.reduces=1`). This serial stage limits scaling (Amdahl's law).
- Small tiers may run slower on 5 VMs because of startup, RPC and network overhead. Report this crossover.
- Report the cold run separately from the 3 warm runs.
