#!/usr/bin/env python3
"""Summarise results/timings.csv: mean/SD, speedup, efficiency, charts.

Usage:
  python3 analyze.py results/timings.csv --baseline s2_1w --workers s2_1w:1,s2:4,s3:4,s1:4
Speedup = T_baseline / T_setup (same tier); efficiency = speedup / workers.
"""

import argparse
import csv
import importlib
import statistics as st
from collections import defaultdict
from typing import Any

# Parse CLI arguments and worker counts per setup.
ap = argparse.ArgumentParser()
ap.add_argument("csv")
ap.add_argument("--baseline", required=True)
ap.add_argument("--workers", required=True)
ap.add_argument("--out", default="results/summary.csv")
a = ap.parse_args()
workers = {k: int(v) for k, v in (x.split(":") for x in a.workers.split(","))}

# Load successful warm runs grouped by (setup, tier).
runs = defaultdict(list)
with open(a.csv, encoding="utf-8") as f:
    for r in csv.DictReader(f):
        if r["run_type"] == "warm" and r["exit_code"] == "0":
            runs[(r["setup"], r["tier"])].append(float(r["seconds"]))

# Aggregate mean/SD and compute speedup/efficiency for each setup.
mean = {k: st.mean(v) for k, v in runs.items()}
rows = []
for (setup, tier), v in sorted(runs.items()):
    base = mean.get((a.baseline, tier))
    sp = base / mean[(setup, tier)] if base else None
    eff = sp / workers[setup] if sp and setup in workers else None
    rows.append(
        [
            setup,
            tier,
            len(v),
            round(mean[(setup, tier)], 2),
            round(st.stdev(v), 2) if len(v) > 1 else 0,
            round(sp, 2) if sp else "",
            round(eff, 2) if eff else "",
        ]
    )

# Write summary CSV and print the same table to stdout.
hdr = ["setup", "tier", "n", "mean_s", "sd_s", "speedup", "efficiency"]
with open(a.out, "w", newline="", encoding="utf-8") as f:
    w = csv.writer(f)
    w.writerow(hdr)
    w.writerows(rows)
print("\t".join(hdr))
for r in rows:
    print("\t".join(map(str, r)))

# Import plotting lazily so CSV analysis still works without matplotlib.
try:
    matplotlib = importlib.import_module("matplotlib")
    matplotlib.use("Agg")
    plt: Any = importlib.import_module("matplotlib.pyplot")
except ImportError as exc:
    raise SystemExit(
        "matplotlib not installed: run `uv sync` to install dependencies"
    ) from exc

# Build one grouped bar chart per metric: runtime, speedup, efficiency.
tiers = sorted({r[1] for r in rows}, key=lambda t: float(str(t).rstrip("gmb")))
setups = sorted({r[0] for r in rows})
charts = (
    (3, "Runtime (s)", "runtime"),
    (5, "Speedup", "speedup"),
    (6, "Efficiency", "efficiency"),
)
for col, name, fn in charts:
    # Create figure and lay out bar positions for all setups and tiers.
    plt.figure(figsize=(6, 4))
    wd = 0.8 / len(setups)
    for i, s in enumerate(setups):
        vals = []
        for t in tiers:
            m = [r for r in rows if r[0] == s and r[1] == t]
            vals.append(m[0][col] if m and m[0][col] != "" else 0)
        plt.bar([x + i * wd for x in range(len(tiers))], vals, wd, label=s)
    # Add labels/legend, then save chart to results/.
    plt.xticks([x + 0.4 - wd / 2 for x in range(len(tiers))], tiers)
    plt.xlabel("Dataset tier")
    plt.ylabel(name)
    plt.legend()
    plt.tight_layout()
    plt.savefig(f"results/{fn}.png", dpi=150)
    plt.close()
print("Charts saved in results/")
