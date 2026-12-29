#!/usr/bin/env python3
"""Draw Figure 8.1: speedup of four workers over one worker in each environment.

Usage (from repo root):
  uv run python src/plot_speedup.py [--results results] [--out results/analyse/figure_8_1.png]
Reads results/<setup>/timings.csv and uses successful warm runs only, like analyze.py.
Speedup = mean runtime with one worker / mean runtime with four workers (same tier).
"""

import argparse
import csv
import statistics as st
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

# Label, one-worker setup (baseline) and four-worker setup of each environment.
ENVIRONMENTS = [
    ("Laptop", "s1_1w", "s1"),
    ("One VM", "s2_1w", "s2"),
    ("Five VMs", "s3_1w", "s3"),
]
# Tier name, legend label and bar colour.
TIERS = [
    ("100mb", "100 MB", "#b7cde6"),
    ("500mb", "500 MB", "#6b93c0"),
    ("1500mb", "1500 MB", "#1f3f6e"),
]


def mean_runtime(results, setup, tier):
    """Return the mean seconds of the successful warm runs of one setup and tier."""
    path = results / setup / "timings.csv"
    with open(path, encoding="utf-8") as f:
        seconds = [
            float(r["seconds"])
            for r in csv.DictReader(f)
            if r["tier"] == tier and r["run_type"] == "warm" and r["exit_code"] == "0"
        ]
    if not seconds:
        raise SystemExit(f"no successful warm runs for {setup} {tier} in {path}")
    return st.mean(seconds)


def main():
    """Compute the nine speedups, print them and save the chart."""
    ap = argparse.ArgumentParser()
    ap.add_argument("--results", type=Path, default=Path("results"))
    ap.add_argument("--out", type=Path, default=Path("results/analyse/figure_8_1.png"))
    a = ap.parse_args()

    plt.rcParams.update(
        {
            "font.family": "serif",
            "font.serif": ["Times New Roman", "Liberation Serif", "DejaVu Serif"],
            "font.size": 9,
        }
    )
    fig, ax = plt.subplots(figsize=(4.4, 2.95), dpi=300)

    # Draw one group of three bars (tiers) per environment.
    print("environment\ttier\tspeedup")
    for j, (tier, label, colour) in enumerate(TIERS):
        for i, (env, one_worker, four_workers) in enumerate(ENVIRONMENTS):
            speedup = mean_runtime(a.results, one_worker, tier) / mean_runtime(
                a.results, four_workers, tier
            )
            print(f"{env}\t{tier}\t{speedup:.2f}")
            x = i + (j - 1) * 0.25
            ax.bar(x, speedup, 0.23, color=colour, label=label if i == 0 else None)
            ax.text(x, speedup + 0.04, f"{speedup:.2f}", ha="center", fontsize=8)

    # Axes, grid, legend, title and the note on how speedup is calculated.
    ax.set_xticks(range(len(ENVIRONMENTS)))
    ax.set_xticklabels([e[0] for e in ENVIRONMENTS])
    ax.set_xlim(-0.5, 2.5)
    ax.set_ylim(0, 2.5)
    ax.set_xlabel("Environment")
    ax.set_ylabel("Speedup")
    ax.tick_params(length=2.5, width=0.6)
    ax.grid(axis="y", color="#e2e2e2", lw=0.5)
    ax.set_axisbelow(True)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    for side in ("left", "bottom"):
        ax.spines[side].set_linewidth(0.6)
    ax.legend(
        fontsize=8,
        frameon=False,
        ncol=3,
        loc="lower center",
        bbox_to_anchor=(0.5, 1.0),
        handlelength=1,
        handleheight=0.9,
        borderaxespad=0.2,
    )
    ax.set_title(
        "Speedup of Four Workers over One Worker",
        fontsize=10,
        fontweight="bold",
        pad=22,
    )
    fig.text(
        0.5,
        -0.02,
        "Note: Speedup = runtime with one worker ÷ runtime with four workers.",
        ha="center",
        fontsize=8,
        style="italic",
    )

    fig.tight_layout()
    a.out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(a.out, bbox_inches="tight", pad_inches=0.04)
    print(f"Chart saved to {a.out}")


if __name__ == "__main__":
    main()
