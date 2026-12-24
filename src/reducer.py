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

K = 2.0


def parse(line):
    hour, c, b, e4, e5 = line.rstrip("\n").split("\t")
    return hour, int(c), int(b), int(e4), int(e5)


def main():
    rows = []
    lines = (ln for ln in sys.stdin if ln.strip())
    for hour, grp in groupby((parse(ln) for ln in lines), key=lambda r: r[0]):
        req = byt = e4 = e5 = 0
        for _, c, b, x4, x5 in grp:
            req += c; byt += b; e4 += x4; e5 += x5
        rows.append((hour, req, byt, e4, e5))

    if len(rows) >= 2:
        reqs = [r[1] for r in rows]
        byts = [r[2] for r in rows]
        req_thr = statistics.mean(reqs) + K * statistics.pstdev(reqs)
        byt_thr = statistics.mean(byts) + K * statistics.pstdev(byts)
    else:
        req_thr = byt_thr = float("inf")

    for hour, req, byt, e4, e5 in rows:
        print(f"{hour}\t{req}\t{byt}\t{e4}\t{e5}\t{int(req > req_thr)}\t{int(byt > byt_thr)}")


if __name__ == "__main__":
    main()
