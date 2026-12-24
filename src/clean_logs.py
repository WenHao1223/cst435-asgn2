#!/usr/bin/env python3
"""Clean Apache/Nginx combined access logs into the project TSV contract.

Output schema (tab separated, no header):
    timestamp_utc  ip  method  path  status  bytes

Usage:
    python3 clean_logs.py access.log clean.tsv [--quarantine bad_lines.log]
    cat access.log | python3 clean_logs.py > clean.tsv

Drop counts are written to stderr.
"""
import argparse
import re
import sys
from collections import Counter
from datetime import datetime, timedelta

LINE_RE = re.compile(
    r'^(\S+) \S+ \S+ \[([^\]]+)\] "([A-Z]+) (\S+)(?: [^"]*)?" (\d{3}) (\d+|-)'
)
MONTHS = {m: i for i, m in enumerate(
    ["Jan", "Feb", "Mar", "Apr", "May", "Jun",
     "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"], start=1)}


def to_utc_iso(raw):
    """'22/Jan/2019:03:56:14 +0330' -> '2019-01-21T23:26:14Z' (None if invalid)."""
    try:
        stamp, offset = raw.split(" ")
        day, mon, rest = stamp.split("/")
        year, hh, mm, ss = rest.split(":")
        sign = -1 if offset[0] == "-" else 1
        delta = timedelta(hours=int(offset[1:3]), minutes=int(offset[3:5])) * sign
        local = datetime(int(year), MONTHS[mon], int(day), int(hh), int(mm), int(ss))
        return (local - delta).strftime("%Y-%m-%dT%H:%M:%SZ")
    except (ValueError, KeyError, IndexError):
        return None


def main():
    """Read access log, write cleaned TSV, report drop counts to stderr."""
    ap = argparse.ArgumentParser()
    ap.add_argument("input", nargs="?", default="-")
    ap.add_argument("output", nargs="?", default="-")
    ap.add_argument("--quarantine", help="write rejected lines here")
    args = ap.parse_args()

    fin = (
        sys.stdin
        if args.input == "-"
        else open(args.input, "r", encoding="utf-8", errors="replace")
    )
    fout = sys.stdout if args.output == "-" else open(args.output, "w", encoding="utf-8")
    fq = open(args.quarantine, "w", encoding="utf-8") if args.quarantine else None

    stats = Counter()
    for line in fin:
        stats["read"] += 1
        m = LINE_RE.match(line)
        if not m:
            stats["dropped_malformed"] += 1
            if fq:
                fq.write(line)
            continue
        ip, raw_ts, method, path, status, size = m.groups()
        status = int(status)
        if not 100 <= status <= 599:
            stats["dropped_bad_status"] += 1
            if fq:
                fq.write(line)
            continue
        ts = to_utc_iso(raw_ts)
        if ts is None:
            stats["dropped_bad_timestamp"] += 1
            if fq:
                fq.write(line)
            continue
        nbytes = 0 if size == "-" else int(size)
        fout.write(f"{ts}\t{ip}\t{method}\t{path}\t{status}\t{nbytes}\n")
        stats["kept"] += 1

    for k in ("read", "kept", "dropped_malformed", "dropped_bad_status", "dropped_bad_timestamp"):
        sys.stderr.write(f"{k}: {stats[k]}\n")


if __name__ == "__main__":
    main()
