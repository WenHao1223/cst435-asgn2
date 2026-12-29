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

# Build one grouped bar chart per metric: runtime, efficiency.
tiers = sorted({r[1] for r in rows}, key=lambda t: float(str(t).rstrip("gmb")))
setups = sorted({r[0] for r in rows})
charts = (
    (3, "Runtime (s)", "runtime"),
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

# Draw the speedup chart (report Figure 8.1): four workers over one worker.
# It reads results/<setup>/timings.csv so each environment uses its own baseline.
def warm_mean(setup, tier):
    """Return the mean seconds of successful warm runs of one setup and tier."""
    with open(f"results/{setup}/timings.csv", encoding="utf-8") as f:
        return st.mean(
            float(r["seconds"])
            for r in csv.DictReader(f)
            if r["tier"] == tier and r["run_type"] == "warm" and r["exit_code"] == "0"
        )


envs = [("Laptop", "s1"), ("One VM", "s2"), ("Five VMs", "s3")]
bars = [("100mb", "#b7cde6"), ("500mb", "#6b93c0"), ("1500mb", "#1f3f6e")]
plt.rcParams["font.family"] = "serif"
plt.rcParams["font.serif"] = ["Times New Roman", "Liberation Serif", "DejaVu Serif"]
plt.rcParams["font.size"] = 9
fig, ax = plt.subplots(figsize=(4.4, 2.95))
for j, (t, colour) in enumerate(bars):
    x = [i + (j - 1) * 0.25 for i in range(len(envs))]
    y = [warm_mean(s + "_1w", t) / warm_mean(s, t) for _, s in envs]
    ax.bar(x, y, 0.23, color=colour, label=t.replace("mb", " MB"))
    for xi, yi in zip(x, y):
        ax.text(xi, yi + 0.04, f"{yi:.2f}", ha="center", fontsize=8)
ax.set_title(
    "Speedup of Four Workers over One Worker", fontsize=10, fontweight="bold", pad=22
)
ax.set_xticks(range(len(envs)))
ax.set_xticklabels([e[0] for e in envs])
ax.set_xlim(-0.5, 2.5)
ax.set_ylim(0, 2.5)
ax.set_xlabel("Environment")
ax.set_ylabel("Speedup")
ax.tick_params(length=2.5, width=0.6)
ax.grid(axis="y", color="#e2e2e2", lw=0.5)
ax.set_axisbelow(True)
ax.spines[["top", "right"]].set_visible(False)
ax.spines[["left", "bottom"]].set_linewidth(0.6)
ax.legend(
    fontsize=8, frameon=False, ncol=3, loc="lower center", bbox_to_anchor=(0.5, 1.0),
    handlelength=1, handleheight=0.9, borderaxespad=0.2,
)
note = "Note: Speedup = runtime with one worker ÷ runtime with four workers."
fig.text(0.5, -0.02, note, ha="center", fontsize=8, style="italic")
fig.tight_layout()
fig.savefig("results/speedup.png", dpi=300, bbox_inches="tight", pad_inches=0.04)
print("Charts saved in results/")
