#!/usr/bin/env python3
"""Hadoop Streaming mapper: hourly traffic.

Input : cleaned TSV (timestamp_utc, ip, method, path, status, bytes)
Output: <YYYY-MM-DDTHH> TAB 1 TAB bytes TAB is_4xx TAB is_5xx
"""
import sys


def main():
    for line in sys.stdin:
        f = line.rstrip("\n").split("\t")
        if len(f) != 6:
            sys.stderr.write("reporter:counter:LogJob,MalformedLines,1\n")
            continue
        try:
            hour = f[0][:13]          # 2019-01-21T23
            status = int(f[4])
            nbytes = int(f[5])
        except ValueError:
            sys.stderr.write("reporter:counter:LogJob,MalformedLines,1\n")
            continue
        e4 = 1 if 400 <= status < 500 else 0
        e5 = 1 if 500 <= status < 600 else 0
        print(f"{hour}\t1\t{nbytes}\t{e4}\t{e5}")


if __name__ == "__main__":
    main()
