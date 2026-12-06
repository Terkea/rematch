"""One measured step of T2 (`run_measured`): its wall time, the whole process tree's peak memory
and the container's CPU time (cgroup v2 `cpu.stat`), written to `<out>/run.json`.

    python benchmarks/ns2/measure.py --out DIR <count|build|first-run> [options]
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

from rematch_lab.experiments import canonical, run_measured

HERE = Path(__file__).resolve().parent
CPU_STAT = Path("/sys/fs/cgroup/cpu.stat")


def cpu_seconds() -> float | None:
    try:
        for line in CPU_STAT.read_text(encoding="ascii").splitlines():
            if line.startswith("usage_usec "):
                return int(line.split()[1]) / 1e6
    except OSError:
        return None
    return None


def main(argv: list[str]) -> int:
    if len(argv) < 3 or argv[0] != "--out":
        raise SystemExit("usage: measure.py --out DIR <command> [options]")
    out = Path(argv[1])
    out.mkdir(parents=True, exist_ok=True)
    c0, t0 = cpu_seconds(), time.monotonic()
    _, peak = run_measured(HERE, out, argv[2:])
    wall, c1 = time.monotonic() - t0, cpu_seconds()
    record = {
        "command": argv[2:],
        "wall_seconds": round(wall, 1),
        "peak_mem_mb": None if peak is None else round(peak, 1),
        "cpu_seconds": None if c0 is None or c1 is None else round(c1 - c0, 1),
    }
    (out / "run.json").write_text(canonical(record), encoding="utf-8")
    print(json.dumps(record), file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
