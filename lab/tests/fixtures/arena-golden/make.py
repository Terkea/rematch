"""Writes this folder's golden files: the arena's output on test_arena_runs.build_fixture.

They were written by the arena as it was before its runs were isolated (commit 07de9235), so the
test that compares with them proves the isolated, parallel arena writes the same. Re-running this
script on today's arena only proves it agrees with itself; regenerate only with a reason.

    cd lab && PYTHONPATH=. python tests/fixtures/arena-golden/make.py
"""

import json
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent.parent))

from test_arena_runs import CHALLENGER, CHAMPION, build_fixture  # noqa: E402

from rematch_lab import arena, experiments  # noqa: E402

with tempfile.TemporaryDirectory() as tmp:
    root = Path(tmp)
    experiments.EXPERIMENTS = root / "experiments"
    experiments.EXPERIMENTS.mkdir()
    build_fixture(experiments.EXPERIMENTS)
    board, out = root / "leaderboard.json", root / "arena.json"
    code = arena.main(
        [
            "--champion",
            CHAMPION,
            "--challenger",
            CHALLENGER,
            "--leaderboard",
            str(board),
            "--overrides",
            str(root / "overrides.json"),
            "--json",
            str(out),
            "--date",
            "2026-11-24",
            "--write",
        ]
    )
    report = json.loads(out.read_text(encoding="utf-8"))
    report.pop("runs", None)
    (HERE / "leaderboard.json").write_bytes(board.read_bytes())
    (HERE / "arena.json").write_text(experiments.canonical(report), encoding="utf-8")
    print("exit", code)
