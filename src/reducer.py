#!/usr/bin/env python3
"""Hadoop Streaming reducer: hourly totals plus deterministic spike flags.

Input is sorted by hour key. Output columns (tab separated):
    hour, requests, bytes, errors_4xx, errors_5xx, spike_requests, spike_bytes

Spike rule: an hour is flagged when its value is greater than
mean + 2 * population SD over all hours. This needs a global view, so the
job must run with ONE reducer (mapreduce.job.reduces=1). The number of hour
keys is tiny, so buffering them in memory is safe.
"""

import statistics
import sys
from itertools import groupby

# Spike threshold multiplier: mean + K * population SD.
K = 2.0


def parse(line):
    """Parse one mapper output line into (hour, requests, bytes, 4xx, 5xx)."""
    hour, c, b, e4, e5 = line.rstrip("\n").split("\t")
    return hour, int(c), int(b), int(e4), int(e5)


def main():
    """Group sorted mapper rows by hour and sum each hour's counters."""
    rows = []
    lines = (ln for ln in sys.stdin if ln.strip())
    for hour, grp in groupby((parse(ln) for ln in lines), key=lambda r: r[0]):
        req = byt = e4 = e5 = 0
        for _, c, b, x4, x5 in grp:
            req += c
            byt += b
            e4 += x4
            e5 += x5
        rows.append((hour, req, byt, e4, e5))

    # Compute global request/byte thresholds from all hourly totals.
    if len(rows) >= 2:
        reqs = [r[1] for r in rows]
        byts = [r[2] for r in rows]
        req_thr = statistics.mean(reqs) + K * statistics.pstdev(reqs)
        byt_thr = statistics.mean(byts) + K * statistics.pstdev(byts)
    else:
        req_thr = byt_thr = float("inf")

    # Emit hourly totals with deterministic spike flags.
    for hour, req, byt, e4, e5 in rows:
        print(
            f"{hour}\t{req}\t{byt}\t{e4}\t{e5}\t{int(req > req_thr)}\t{int(byt > byt_thr)}"
        )


if __name__ == "__main__":
    main()
