"""Clean synthetic players with every weakness key production can rank live.

EXP-0002's generator, which EXP-0013 to EXP-0041 use for clean players, gives a player five
keys (W1, W4.missed, W7.traps, W9b and W5). This one gives a player every key that production's
default benchmark can compare, so a clean player meets as many tests as a real one does.

**Which keys can be live.** Production ranks a key only when its estimate has a benchmark
(`EstimateReason::NoBenchmark` forces priority 0, `profile_core::stats::priority`). The default
benchmark is the peer benchmark (ADR 0080, `BenchmarkSource::Peers`), and it serves rows only for
what an unenriched opponent side measures exactly (`profile::peer_benchmark::is_peer_comparable`):
W1, W4.missed, W4.allowed, W7.traps, W9a and W9b. W5 has no peer row by design, so it is compared
with the evaluation's own baseline (`model_baseline`, ADR 0101); no other key has one. So of the
17 `RANKABLE` keys (`profile_core::constants`), **seven are live** ([`LIVE`]) and ten never rank
on the default benchmark ([`DEAD`]):

- W6 and W7.prep: in a game against the player, the opponent's W6 is the player's own W5
  mirrored, and the opponent's opening eval is the player's (ADR 0081), so they get no peer row;
- W2, W3.shallow, W3.deep, W8.basics, W8.advanced, W9c, W10 and W11: their detectors need the
  enrichment (threat and best lines, MultiPV, the tablebase, Maia), which the opponent side never
  gets (ADR 0080, section 2), so they get no peer row either.

A dead key's data cannot change a ranking: without a benchmark it is `NoBenchmark` whatever its
counts. So the generator gives dead keys no series. Under the opt-in Lichess band reference
(`BENCHMARK_SOURCE=lichess-bands`), whose reference games are fully enriched, all seventeen could
be live; that source is not modelled here, because nothing in the lab measures the enrichment
keys' peer rates (`cli lab observe` reads the evaluations only).

**The keys' parameters** (chances a game, the peers' rate by band, the dispersion, the row):

- The five EXP-0002 keys keep EXP-0002's registered design exactly (its `KEYS`, `BANDS` and
  `stat`, imported from its frozen `analysis.py`; its preregistration, section 7, gives their
  sources). So at the same seeds and on those five keys this is EXP-0013's clean arm.
- W4.allowed and W9a take production's chance structure from their detectors (W4.allowed: every
  eligible own move; W9a: one chance a clocked game) and their rates from a measured band
  reference ([`REFERENCE_FILE`]): real Lichess rapid games with Lichess's evaluations, observed
  by production's eval-only path (`cli lab observe`) and aggregated by production's band
  reference (`cli lab reference`, ADR 0124). Its median is set to its pooled rate, as a peer row's
  is (ADR 0081), and its EPL per event is the measured one. `python -m rematch_lab.generators
  measure` rebuilds the file; its `provenance` names the input and the algorithm.

**Limits.** The keys are drawn independently, at exact rates, against exact benchmarks; real
players' keys are correlated and their benchmarks are estimated from 10 or more opponents. The
two measured keys come from Lichess bands, not from chess.com peers. The schedule is EXP-0002's
two games a day. None of this is a D3 measurement: that needs a registered experiment.
"""

from __future__ import annotations

import argparse
import importlib.util
import json
import sys
from collections.abc import Iterator, Mapping
from dataclasses import dataclass
from datetime import timedelta
from functools import cache
from pathlib import Path
from types import ModuleType
from typing import Any

import numpy as np

from .experiments import seed
from .models import BandReferenceStat, LabPoint, PlayerFacts

LAB_ROOT = Path(__file__).resolve().parent.parent
EXPERIMENTS = LAB_ROOT / "experiments"
#: The measured band reference of the keys EXP-0002 does not have (see the module docs).
REFERENCE_FILE = LAB_ROOT / "benchmarks" / "clean17" / "reference.json"

#: `profile_core::constants::RANKABLE`, in its order (a test reads it from `constants.rs`).
RANKABLE = (
    "W1", "W2", "W3.shallow", "W3.deep", "W4.missed", "W4.allowed", "W5", "W6", "W7.traps",
    "W7.prep", "W8.basics", "W8.advanced", "W9a", "W9b", "W9c", "W10", "W11",
)

#: The keys the default benchmark never compares, and why (`is_peer_comparable`, ADR 0080/0081).
MIRROR = "no peer row: in a game against the player it is the player's own episode mirrored (ADR 0081)"
ENRICHMENT = (
    "no peer row: its detector needs the enrichment the opponent side never gets (ADR 0080, "
    "section 2)"
)
DEAD: dict[str, str] = {
    "W2": ENRICHMENT,
    "W3.shallow": ENRICHMENT,
    "W3.deep": ENRICHMENT,
    "W6": MIRROR,
    "W7.prep": MIRROR,
    "W8.basics": ENRICHMENT,
    "W8.advanced": ENRICHMENT,
    "W9c": ENRICHMENT,
    "W10": ENRICHMENT,
    "W11": ENRICHMENT,
}

#: The keys measured for this generator, and their chances a game (production's detectors).
MEASURED = {
    # Every eligible own move (`detectors::w4_allowed`): many a game, like W1's.
    "W4.allowed": "poisson",
    # One chance a clocked, non-daily game (`detectors::w9a`).
    "W9a": "one",
}

BANDS = ("B1", "B2", "B3")  # EXP-0002's
DISPERSIONS = ("none", "de1.5")  # EXP-0002's
SCHEDULE = "spread"  # EXP-0002's two games a day


@cache
def exp0002() -> ModuleType:
    """EXP-0002's frozen analysis.py, loaded as a private module (never edited): its `KEYS`,
    `BANDS`, `odds_scale`, `stat`, `chances`, `events` and `PLAYED`."""
    path = EXPERIMENTS / "EXP-0002" / "analysis.py"
    spec = importlib.util.spec_from_file_location("exp0002_generator", path)
    if spec is None or spec.loader is None:
        raise RuntimeError("EXP-0002's analysis.py is missing")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@cache
def measured_reference() -> dict[str, Any]:
    return json.loads(REFERENCE_FILE.read_text(encoding="utf-8"))


@dataclass(frozen=True)
class KeySpec:
    """One live key: its chances a game (an EXP-0002 `chances` spec), the mean chances of a game
    that has any (for the overdispersion, `None` for at most one chance a game), the peers' rate
    by band, and whether that rate is a peer row (else the evaluation baseline, W5)."""

    key: str
    chances: tuple
    per_game: float | None
    rate: Mapping[str, float]
    peer: bool
    epl_per_event: float | None  # None: EXP-0002's row (`stat`)
    source: str


def _from_exp0002(key: str) -> KeySpec:
    g = exp0002()
    k = g.KEYS[key]
    return KeySpec(
        key=key,
        chances=tuple(k["chances"]),
        per_game=k["per_game"],
        rate={b: g.peer_rate(key, b) for b in BANDS},
        peer=bool(k["peer"]),
        epl_per_event=None,
        source="EXP-0002 section 7 (analysis.py KEYS)",
    )


def _from_reference(key: str) -> KeySpec:
    ref = measured_reference()
    rows = ref["rows"][key]
    kind = MEASURED[key]
    if kind == "poisson":
        per_game = float(rows["B2"]["opps_per_game"])
        chances: tuple = ("poisson", per_game)
    else:
        per_game, chances = None, ("one",)
    return KeySpec(
        key=key,
        chances=chances,
        per_game=per_game,
        rate={b: float(rows[b]["pooled_rate"]) for b in BANDS},
        peer=True,
        epl_per_event=float(rows["B2"]["epl_per_event"]),
        source=f"{REFERENCE_FILE.relative_to(LAB_ROOT).as_posix()} (cli lab reference)",
    )


@cache
def live_keys() -> dict[str, KeySpec]:
    """The seven live keys, in `RANKABLE` order."""
    specs = {k: _from_exp0002(k) for k in exp0002().KEYS}
    specs.update({k: _from_reference(k) for k in MEASURED})
    return {k: specs[k] for k in RANKABLE if k in specs}


LIVE = ("W1", "W4.missed", "W4.allowed", "W5", "W7.traps", "W9a", "W9b")


def true_rate(spec: KeySpec, band: str, rho: float) -> float:
    """The player's rate: the peers' rate at `rho` times their odds (1 is a clean player)."""
    return exp0002().odds_scale(spec.rate[band], rho)


def benchmark_row(spec: KeySpec, band: str) -> BandReferenceStat:
    """The key's row at `band`: EXP-0002's `stat` for its own keys; for a measured key the same
    shape (median and pooled rate at the peers' rate, quartiles at 0.6, 0.85 and 1.5 times it)
    with the measured EPL per event."""
    g = exp0002()
    if spec.epl_per_event is None:
        return g.stat(spec.key, spec.rate[band], peer=spec.peer)
    row = g.stat(spec.key, spec.rate[band], peer=True)
    return row.model_copy(update={"epl_per_event": spec.epl_per_event})


def cell_seed_name(band: str, rho: float, disp: str, key: str) -> str:
    """Each key draws from its own stream, so adding or removing a key never moves another's."""
    return f"clean17/{band}/{rho}/{disp}/{key}"


def simulate_cell(
    namespace: str, band: str, disp: str, players: int, games: int, rho: float = 1.0
) -> dict[str, np.ndarray]:
    """Per live key, a `(2, players, games)` array of chances and events, by EXP-0002's
    `chances` and `events` (a design effect of 1.5 at `de1.5` for the keys with many chances)."""
    g = exp0002()
    out: dict[str, np.ndarray] = {}
    for key, spec in live_keys().items():
        rng = np.random.default_rng(seed(namespace, cell_seed_name(band, rho, disp, key)))
        c = g.chances(rng, spec.chances, players * games).reshape(players, games)
        e = g.events(rng, c.ravel(), true_rate(spec, band, rho), spec.per_game, disp)
        out[key] = np.stack([c, e.reshape(c.shape)])
    return out


def facts(
    band: str, pid: str, data: Mapping[str, np.ndarray], i: int, games: int
) -> PlayerFacts:
    """Player `i`'s first `games` games as lab facts: a series per live key, the peer rows of
    the six peer keys and W5's evaluation baseline, on EXP-0002's two-games-a-day schedule."""
    g = exp0002()
    total = next(iter(data.values())).shape[2]
    played = [g.ANCHOR - g.SPACING * total + g.SPACING * t for t in range(total)]
    series = {
        key: [
            LabPoint(played_at=played[t], events=int(arr[1, i, t]), opportunities=int(arr[0, i, t]))
            for t in range(games)
        ]
        for key, arr in data.items()
    }
    specs = live_keys()
    return PlayerFacts(
        id=pid,
        now=played[games - 1] + timedelta(hours=1),
        band=band,
        games_in_window=games,
        series=series,
        reference={f"weakness:{k}": benchmark_row(s, band) for k, s in specs.items() if s.peer},
        model_reference={k: benchmark_row(s, band) for k, s in specs.items() if not s.peer},
    )


def clean_players(
    namespace: str,
    players_per_cell: int,
    checkpoints: tuple[int, ...] = (30,),
    bands: tuple[str, ...] = BANDS,
    dispersions: tuple[str, ...] = DISPERSIONS,
    rho: float = 1.0,
) -> Iterator[tuple[dict[str, Any], PlayerFacts]]:
    """Every player of every band x dispersion cell at every checkpoint: `(meta, facts)`, where
    `meta` holds the cell, the player's index and the games."""
    games = max(checkpoints)
    for band in bands:
        for disp in dispersions:
            data = simulate_cell(namespace, band, disp, players_per_cell, games, rho)
            for i in range(players_per_cell):
                for gm in checkpoints:
                    pid = f"{band}-{disp}-{i:03d}-{gm}"
                    meta = {"band": band, "disp": disp, "player": i, "games": gm}
                    yield meta, facts(band, pid, data, i, gm)


def design() -> dict[str, Any]:
    """The generator's parameters and their sources, for a results file."""
    return {
        "live": {
            k: {
                "chances": list(s.chances),
                "per_game": s.per_game,
                "rate": {b: s.rate[b] for b in BANDS},
                "benchmark": "peer row" if s.peer else "evaluation baseline",
                "epl_per_event": s.epl_per_event,
                "source": s.source,
            }
            for k, s in live_keys().items()
        },
        "dead": DEAD,
        "bands": list(BANDS),
        "dispersions": list(DISPERSIONS),
        "schedule": SCHEDULE,
    }


# ---- the measured reference (`python -m rematch_lab.generators measure`) ------------------------

#: EXP-0029's cohort month: Lichess rapid games with evaluations that passed the band
#: reference's filter (`lichess-db` `reference_filter`), one JSON object a line.
COHORT_GAMES = "exp29-cohort/2025-10/games.jsonl"
MEASURE_GAMES = 20_000
OBSERVE_BATCH = 500


def lichess_band(rating: int) -> str:
    """`profile_core::bands::band_of` on a Lichess rating (no offset)."""
    return (
        "B0" if rating < 900 else "B1" if rating < 1300 else "B2" if rating < 1700
        else "B3" if rating < 2000 else "B4" if rating < 2300 else "B5"
    )


def lichess_time_class(base: int, inc: int) -> str:
    est = base + 40 * inc
    return (
        "bullet" if est < 179 else "blitz" if est < 479 else "rapid" if est < 1499
        else "classical"
    )


def measure(games_path: Path, n_games: int) -> dict[str, Any]:  # pragma: no cover - needs the cli
    """Observes the first `n_games` standard rapid games of `games_path` (`cli lab observe`, the
    start position searched by Stockfish as EXP-0009 does) and aggregates every side with
    production's band reference (`cli lab reference`). Returns the B1-B3 `both` rows of the
    eval-only keys, with the provenance."""
    import hashlib

    import rematch_lab as lab
    from rematch_lab.models import GivenSearch, ObserveGame, ObserveRequest, ReferenceGameSide

    e9 = _load("exp0009_generator", EXPERIMENTS / "EXP-0009" / "analysis.py")
    s = lab.evaluate([e9.START_FEN], nodes=e9.START_NODES).searches[0]
    start = GivenSearch(fen=s.fen, score=s.score, best_uci=s.best_uci)

    digest = hashlib.sha256()
    sides: list[ReferenceGameSide] = []
    counts = {"lines": 0, "games": 0, "not_rapid": 0, "not_standard": 0, "failed": 0}
    algorithm_ids: set[str] = set()
    batch: list[ObserveGame] = []
    meta: dict[str, dict[str, Any]] = {}

    def flush() -> None:
        if not batch:
            return
        resp = lab.observe(ObserveRequest(games=batch, searches=[start]))
        algorithm_ids.add(resp.algorithm_id)
        for og in resp.games:
            if og.error:
                counts["failed"] += 1
                continue
            m = meta[og.id]
            for side in og.sides:
                own, opp = m["elos"][side.color]
                sides.append(
                    ReferenceGameSide(
                        player=m["players"][side.color], band=lichess_band(own),
                        time_class="rapid", color=side.color, player_rating=own,
                        opponent_rating=opp, keys=side.keys,
                    )
                )
        batch.clear()
        meta.clear()

    with games_path.open("rb") as f:
        for raw in f:
            if counts["games"] >= n_games:
                break
            counts["lines"] += 1
            digest.update(raw)
            g = json.loads(raw)
            if lichess_time_class(g["base_seconds"], g["increment_seconds"]) != "rapid":
                counts["not_rapid"] += 1
                continue
            if not e9.standard(g["pgn"]):
                counts["not_standard"] += 1
                continue
            counts["games"] += 1
            meta[g["id"]] = {
                # A player outside the cohort's sample has no pseudonym: one of their own.
                "players": {c: g[c] or f"{g['id']}:{c}" for c in ("white", "black")},
                "elos": {
                    "white": (g["white_elo"], g["black_elo"]),
                    "black": (g["black_elo"], g["white_elo"]),
                },
            }
            batch.append(
                ObserveGame(
                    id=g["id"], pgn=g["pgn"], base_seconds=g["base_seconds"],
                    increment_seconds=g["increment_seconds"],
                    lichess_evals=e9.lichess_evals(g["pgn"]), sides=["white", "black"],
                    white_rating=g["white_elo"], black_rating=g["black_elo"],
                    termination=g["termination"],
                )
            )
            if len(batch) >= OBSERVE_BATCH:
                flush()
    flush()
    ref = lab.reference(sides)
    algorithm_ids.add(ref.algorithm_id)
    if len(algorithm_ids) != 1:
        raise SystemExit("the algorithm_id changed during the measurement")
    rows: dict[str, dict[str, Any]] = {}
    for cell in ref.cells:
        if cell.side != "both" or cell.time_class != "rapid" or cell.band not in BANDS:
            continue
        for st in cell.stats:
            key = st.metric.removeprefix("weakness:")
            rows.setdefault(key, {})[cell.band] = {
                "pooled_rate": st.pooled_rate,
                "median": st.median,
                "p25": st.p25,
                "p75": st.p75,
                "epl_per_event": st.epl_per_event,
                "opps_per_game": st.opps_per_game,
                "n_players": st.n_players,
                "n_games": st.n_games,
                "low_sample": st.low_sample,
                "cell_games": cell.games,
            }
    return {
        "provenance": {
            "input": COHORT_GAMES,
            "input_lines_sha256": digest.hexdigest(),
            "algorithm_id": algorithm_ids.pop(),
            "start_search_nodes": e9.START_NODES,
            "counts": counts,
            "sides": len(sides),
            "command": "python -m rematch_lab.generators measure",
        },
        "rows": {k: rows[k] for k in sorted(rows)},
    }


def _load(name: str, path: Path) -> ModuleType:
    spec = importlib.util.spec_from_file_location(name, path)
    if spec is None or spec.loader is None:
        raise RuntimeError(f"{path} is missing")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def main(argv: list[str] | None = None) -> int:  # pragma: no cover - a command
    from .experiments import data_dir

    ap = argparse.ArgumentParser(prog="python -m rematch_lab.generators")
    sub = ap.add_subparsers(dest="cmd", required=True)
    m = sub.add_parser("measure", help="rebuild the measured band reference of W4.allowed and W9a")
    m.add_argument("--games", type=int, default=MEASURE_GAMES)
    m.add_argument("--out", default=str(REFERENCE_FILE))
    sub.add_parser("design", help="print the generator's parameters and their sources")
    args = ap.parse_args(argv)
    if args.cmd == "design":
        json.dump(design(), sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0
    out = measure(data_dir() / COHORT_GAMES, args.games)
    Path(args.out).parent.mkdir(parents=True, exist_ok=True)
    Path(args.out).write_text(json.dumps(out, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return 0


if __name__ == "__main__":  # pragma: no cover
    raise SystemExit(main())
