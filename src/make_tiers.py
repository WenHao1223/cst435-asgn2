#!/usr/bin/env python3
"""Build deterministic dataset tiers from clean.tsv and freeze SHA-256 checksums.

Usage: python3 make_tiers.py clean.tsv tiers/ [--sizes 100mb=100,500mb=500,1500mb=1500]

Sizes are in MB. Lines are copied in order until the target size is reached.
If clean.tsv is smaller than a target, the file is replayed with timestamps
shifted forward by --shift-days per pass (deterministic, no randomness).
"""

import argparse
import hashlib
import os
from datetime import datetime, timedelta


def shift(line, days):
    """Shift the leading UTC timestamp of a cleaned TSV line."""
    f = line.split("\t", 1)
    t = datetime.strptime(f[0], "%Y-%m-%dT%H:%M:%SZ") + timedelta(days=days)
    return t.strftime("%Y-%m-%dT%H:%M:%SZ") + "\t" + f[1]


def build(src, dst, target, shift_days):
    """Write and hash lines until the output file reaches the target size."""
    written, passes = 0, 0
    sha = hashlib.sha256()
    with open(dst, "wb") as out:
        while written < target:
            with open(src, "r", encoding="utf-8") as fin:
                n_before = written
                for line in fin:
                    # Replay passes shift timestamps to keep generated data valid.
                    if passes:
                        line = shift(line, passes * shift_days)
                    b = line.encode()
                    if written + len(b) > target:
                        written = target
                        break
                    out.write(b)
                    sha.update(b)
                    written += len(b)
                # Guard against an empty source file causing an infinite loop.
                if written == n_before:
                    raise SystemExit("source file is empty")
            passes += 1
    return sha.hexdigest()


def main():
    """Parse output directory, tier sizes, and timestamp shift."""
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("outdir")
    ap.add_argument("--sizes", default="100mb=100,500mb=500,1500mb=1500")
    ap.add_argument("--shift-days", type=int, default=60)
    a = ap.parse_args()
    os.makedirs(a.outdir, exist_ok=True)
    # Build each requested tier and collect checksum manifest entries.
    lines = []
    for spec in a.sizes.split(","):
        name, mb = spec.split("=")
        dst = os.path.join(a.outdir, f"{name}.tsv")
        digest = build(a.src, dst, int(float(mb) * 1024 * 1024), a.shift_days)
        lines.append(f"{digest}  {name}.tsv")
        print(f"{name}.tsv  {os.path.getsize(dst)} bytes  sha256={digest[:16]}...")
    # Write SHA256SUMS for cross-machine integrity verification.
    with open(os.path.join(a.outdir, "SHA256SUMS"), "w", encoding="utf-8") as f:
        f.write("\n".join(lines) + "\n")


if __name__ == "__main__":
    main()
