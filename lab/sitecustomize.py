"""Peak memory of an experiment's run (ADR 0121, G17).

`rematch_lab.experiments.run_measured` runs `analysis.py` exactly as before, with the lab on
PYTHONPATH, so Python imports this module at start-up. It does nothing unless
`REMATCH_PEAK_FILE` is set. Then, at exit, the process that started (not a forked worker) writes
its VmHWM, the high-water mark of its own resident memory in KiB, to that file.

VmHWM belongs to the process's memory map, which exec replaces, so it counts only the analysis.
`ru_maxrss` of a child does not: Linux carries the parent's high-water mark across fork and exec,
so a large test runner made a 64 MB script read as 627 MB (#177's lab job).
"""

import atexit
import os

_PATH = os.environ.get("REMATCH_PEAK_FILE")
_PID = os.getpid()


def _write_peak() -> None:
    if os.getpid() != _PID:
        return
    try:
        with open("/proc/self/status", encoding="ascii") as f:
            for line in f:
                if line.startswith("VmHWM:"):
                    with open(_PATH, "w", encoding="ascii") as out:
                        out.write(line.split()[1])
                    return
    except OSError:
        pass


if _PATH:
    atexit.register(_write_peak)
