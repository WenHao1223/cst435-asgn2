#!/usr/bin/env python3
"""Single-process reference implementation of the hourly traffic job.

Reads the cleaned TSV (timestamp_utc, ip, method, path, status, bytes) and prints
the same 7 columns as mapper.py | sort | reducer.py:
    hour, requests, bytes, errors_4xx, errors_5xx, spike_requests, spike_bytes

Usage (from repo root):  python3 src/plain_python.py data/clean.tsv > out.tsv
Elapsed time is printed to stderr, so it can serve as the non-distributed baseline.
"""

import statistics
import sys
import time
from collections import defaultdict

K = 2.0  # spike threshold: mean + K * population SD


def main(path):
    """Aggregate hourly request stats from cleaned TSV and print spike summary."""
    start = time.perf_counter()
    totals = defaultdict(lambda: [0, 0, 0, 0])  # requests, bytes, 4xx, 5xx

    with open(path, encoding="utf-8") as f:
        for line in f:
            p = line.rstrip("\n").split("\t")
            if len(p) != 6:
                continue
            try:
                status, nbytes = int(p[4]), int(p[5])
            except ValueError:
                continue
            t = totals[p[0][:13]]  # hour key, e.g. 2019-01-22T10
            t[0] += 1
            t[1] += nbytes
            t[2] += 400 <= status < 500
            t[3] += 500 <= status < 600

    hours = sorted(totals)
    if len(hours) >= 2:
        reqs = [totals[h][0] for h in hours]
        byts = [totals[h][1] for h in hours]
        req_thr = statistics.mean(reqs) + K * statistics.pstdev(reqs)
        byt_thr = statistics.mean(byts) + K * statistics.pstdev(byts)
    else:
        req_thr = byt_thr = float("inf")

    for h in hours:
        r, b, e4, e5 = totals[h]
        print(f"{h}\t{r}\t{b}\t{e4}\t{e5}\t{int(r > req_thr)}\t{int(b > byt_thr)}")

    sys.stderr.write(f"elapsed: {time.perf_counter() - start:.2f}s\n")


if __name__ == "__main__":
    main(sys.argv[1])
