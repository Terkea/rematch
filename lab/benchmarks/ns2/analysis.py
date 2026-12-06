"""T2's entry for `rematch_lab.experiments.run_measured`: `analysis.py --out DIR <command> ...`
runs `rematch_lab.ns2_tables` (count, build or first-run) with its results in DIR."""

from __future__ import annotations

import sys

from rematch_lab import ns2_tables

if __name__ == "__main__":
    args = sys.argv[1:]
    if len(args) < 3 or args[0] != "--out":
        raise SystemExit("usage: analysis.py --out DIR <count|build|first-run> [options]")
    raise SystemExit(ns2_tables.main([args[2], "--out", args[1], *args[3:]]))
