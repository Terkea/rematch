"""T2's table builder (lab/benchmarks/ns2/DESIGN.md, "Before the first real run", item 2).

It turns one split's two month files (ADR 0114's `players.jsonl` and `games.jsonl`) into the
tables `rematch_lab.ns2` scores: one `ns2-facts-v1` unit per qualifying player of the pool, and
the pre-month band reference. Every measured number comes from the production Rust code through
the bridge: `cli lab observe` (each game side's key counts and `epl`), `cli lab reference` (the
band reference) and `cli lab timeline` (each pre-month series' state, which the rank reads as
the build's stored outcome). Python selects, counts and joins; it computes no evaluation, event
or rate.

The rules (DESIGN.md, sections 1, 2 and 4):

- **Windows.** T is 00:00 UTC on the first day of the post month. Before T: every analysed game
  of the pre-month file that started before T. After T: the post-month file's games that started
  at or after T; the first `POST_READ` of a unit's in file order are observed, and the first 40 by
  (start, id) that observe are kept. A game the observer fails on, or one not standard chess from
  the start position, is dropped.
- **The pool** (from the players files only, `count`): a pseudonym whose hash fraction is in the
  split's range, with at least 30 analysed rapid games in the pre month and 40 in the post month,
  rated below 2000 at the end of the pre month (the mean rating after its last five rapid games).
  A pool player becomes a unit when, after observing, it still has 30 games before T, 40 after,
  and some points lost after T.
- **The band reference** is built from the pre month only, from players of the split's range who
  are not in the pool (so no namespace can select them as units): at least `REF_MIN_GAMES`
  analysed games in the pre month, the `REF_PER_BAND` smallest sha256("T2/reference", pseudonym)
  per band, each with their first `REF_GAMES` games in file order. A player's band is the band of
  their rating at the end of the pre month.
- **Memory.** The month files are read line by line; only the sides of selected players are
  parsed and observed, and each observed side is written at once to a bucket file on disk. The
  units are then built one bucket at a time. Nothing holds a month.

Every source file's sha256 is taken while it is read and goes into `inputs.sha256`.

    python -m rematch_lab.ns2_tables count --split dev --out DIR
    python -m rematch_lab.ns2_tables build --split dev --out DIR [--workers N]
    python -m rematch_lab.ns2_tables first-run --tables DIR --namespace NS --out DIR

The sealed split is never built here: only a tournament's `--promote` opens a shard.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import math
import os
import re
import shutil
import sys
import time
import uuid
from collections import defaultdict
from collections.abc import Callable, Iterable, Iterator, Mapping, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import bridge, ns2
from .experiments import canonical, data_dir
from .models import EngineScore, GivenSearch, ObserveGame, ObserveRequest, ObserveResponse

TABLES_SCHEMA = "t2-ns2-tables-v1"
KEYS: tuple[str, ...] = ns2.EVAL_ONLY_KEYS
MIN_PRE = ns2.MIN_PRE_GAMES
POST = ns2.POST_GAMES
POST_READ = 48  # post games observed per unit, so a failed game or two still leaves 40
MAX_RATING = 2000
ENDS = 5
REF_NAMESPACE = "T2/reference"
REF_PER_BAND = 2000
REF_MIN_GAMES = 10
REF_GAMES = 30
UNIT_BANDS = ("B0", "B1", "B2", "B3")
#: The keys the default peer benchmark serves rows for (`profile::peer_benchmark::
#: is_peer_comparable`, ADR 0080) and the keys with an evaluation baseline instead
#: (`profile_core::stats::priority::model_baseline`, ADR 0101). A test checks both against the
#: Rust sources.
PEER_COMPARABLE: tuple[str, ...] = ("W1", "W4.missed", "W4.allowed", "W7.traps", "W9a", "W9b")
MODEL_BASELINE: tuple[str, ...] = ("W5",)
#: P1's planted keys for the champion: the eval-only keys production can rank on its default
#: benchmark. W6 and W7.prep are mirrors with no peer row (ADR 0081), so the champion never
#: ranks them there, and a flaw planted in them tests nothing (DESIGN.md, section 5, the
#: correction made after the first P1 result).
PLANTABLE: tuple[str, ...] = tuple(k for k in KEYS if k in PEER_COMPARABLE + MODEL_BASELINE)
WINDOW_RULE = (
    f"pre: pre-month file, start < t, every analysed game; post: post-month file, start >= t, "
    f"the first {POST_READ} in file order observed, the first {POST} by (start, id) kept; "
    f"reference: pre month, players outside the pool, {REF_PER_BAND} a band by "
    f"sha256({REF_NAMESPACE}), the first {REF_GAMES} games each"
)
START_FEN = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1"
START_NODES = 1_000_000  # EXP-0009's start search, at production's ENGINE_NODES
BATCH = 500
CHUNK = 200  # players a profile, rank or timeline call
CHUNK_BYTES = 8 << 20

COMMENT = re.compile(r"\{([^}]*)\}")
EVAL = re.compile(r"\[%eval (#?)(-?\d+(?:\.\d+)?)\]")
HEADER = re.compile(r'^\[(\w+) "(.*)"\]$', re.MULTILINE)
#: A games.jsonl line's leading fields, in the order `lichess-db cohort` writes them.
LINE_HEAD = re.compile(
    rb'^\{"id":"([^"]+)","utc":(\d+),.*?"white":(?:null|"([0-9a-f]{32})"),'
    rb'"black":(?:null|"([0-9a-f]{32})")'
)


def log(msg: str) -> None:
    print(f"t2-tables: {msg}", file=sys.stderr, flush=True)


# ---- the split ----------------------------------------------------------------------------------


@dataclass(frozen=True)
class Split:
    name: str
    data: str  # the cohort directory inside the data directory
    pre: str  # YYYY-MM
    post: str
    ranges: tuple[tuple[float, float], ...]

    @property
    def t(self) -> str:
        return f"{self.post}-01T00:00:00Z"

    @property
    def t_epoch(self) -> int:
        return int(datetime.fromisoformat(self.t.replace("Z", "+00:00")).timestamp())

    def path(self, month: str, name: str, root: Path | None = None) -> Path:
        return (root or data_dir()) / self.data / month / name

    def rel(self, month: str, name: str) -> str:
        return f"{self.data}/{month}/{name}"


#: DESIGN.md, section 2: the dev split. The sealed split is a tournament's (`--promote`).
SPLITS = {"dev": Split("dev", "exp29-cohort", "2026-02", "2026-03", ((0.3, 0.9),))}


def fraction(h: str) -> float:
    """The pseudonym's hash fraction, as `lichess-db` computes it (the first 8 bytes)."""
    return int(h[:16], 16) / 2**64


def in_split(h: str, split: Split) -> bool:
    f = fraction(h)
    return any(lo <= f < hi for lo, hi in split.ranges)


def band(r: float) -> str:
    return "B0" if r < 900 else "B1" if r < 1300 else "B2" if r < 1700 else "B3" if r < 2000 else "B4"


def rating_end(p: Mapping[str, Any]) -> float:
    """The mean rating after the month's last five rapid games."""
    last = [float(x[3]) for x in p["last"][-ENDS:]]
    return sum(last) / len(last)


def rank_hash(namespace: str, h: str) -> str:
    return hashlib.sha256(f"{namespace}\x00{h}".encode()).hexdigest()


def iso(utc: int) -> str:
    return datetime.fromtimestamp(utc, UTC).strftime("%Y-%m-%dT%H:%M:%SZ")


def game_uuid(game_id: str) -> str:
    """A stable UUID for a Lichess game id (the timeline orders same-instant games by id)."""
    return str(uuid.uuid5(uuid.NAMESPACE_URL, f"https://lichess.org/{game_id}"))


# ---- streaming with a checksum ------------------------------------------------------------------


def lines_of(path: Path, digest: Any) -> Iterator[bytes]:
    """The file's lines (bytes, newline kept), read in chunks; every byte goes into `digest`."""
    rest = b""
    with path.open("rb") as f:
        while chunk := f.read(CHUNK_BYTES):
            digest.update(chunk)
            buf = rest + chunk
            start = 0
            while (end := buf.find(b"\n", start)) != -1:
                yield buf[start : end + 1]
                start = end + 1
            rest = buf[start:]
    if rest:
        yield rest


def sha256_file(path: Path) -> str:
    d = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(CHUNK_BYTES):
            d.update(chunk)
    return d.hexdigest()


# ---- the count (players files only) -------------------------------------------------------------


def read_players(split: Split, month: str, digests: dict[str, str], root: Path | None = None
                 ) -> dict[str, dict[str, Any]]:
    """The month's players in the split's range: their analysed and rapid counts and their rating
    at the end of the month. The file's sha256 goes into `digests`."""
    d = hashlib.sha256()
    out: dict[str, dict[str, Any]] = {}
    for line in lines_of(split.path(month, "players.jsonl", root), d):
        h = line[6:38].decode("ascii")  # '{"h":"<32 hex>"', the line's first field
        if not in_split(h, split):
            continue
        p = json.loads(line)
        if p["h"] != h:
            raise SystemExit(f"{split.rel(month, 'players.jsonl')}: a line's first field is not h")
        out[h] = {"eval": p["eval_games"], "rapid": p["rapid_games"], "r_end": rating_end(p)}
    digests[split.rel(month, "players.jsonl")] = d.hexdigest()
    return out


def count(split: Split, root: Path | None = None) -> dict[str, Any]:
    """The pool and the reference sample, from the players files only (DESIGN.md, section 2's
    first approved step), with the count each rule leaves and the games each will observe."""
    digests: dict[str, str] = {}
    pre = read_players(split, split.pre, digests, root)
    post = read_players(split, split.post, digests, root)
    flow: dict[str, int] = {"in_range_pre": len(pre)}
    a = [h for h in pre if pre[h]["eval"] >= MIN_PRE]
    flow["pre_30_analysed"] = len(a)
    a = [h for h in a if post.get(h, {}).get("eval", 0) >= POST]
    flow["and_post_40_analysed"] = len(a)
    a = [h for h in a if pre[h]["r_end"] < MAX_RATING]
    flow["and_below_2000"] = len(a)
    pool = sorted(a)
    pool_set = set(pool)
    by_band: dict[str, int] = defaultdict(int)
    for h in pool:
        by_band[band(pre[h]["r_end"])] += 1
    candidates: dict[str, list[str]] = defaultdict(list)
    for h, p in pre.items():
        b = band(p["r_end"])
        if h not in pool_set and p["eval"] >= REF_MIN_GAMES and b in UNIT_BANDS:
            candidates[b].append(h)
    reference = {
        b: sorted(sorted(hs, key=lambda h: rank_hash(REF_NAMESPACE, h))[:REF_PER_BAND])
        for b, hs in sorted(candidates.items())
    }
    games = {
        "pre_analysed": sum(pre[h]["eval"] for h in pool),
        "post_read_at_most": sum(min(post[h]["eval"], POST_READ) for h in pool),
        "reference_at_most": sum(min(pre[h]["eval"], REF_GAMES) for hs in reference.values()
                                 for h in hs),
    }
    return {
        "split": split.name,
        "pre": split.pre,
        "post": split.post,
        "t": split.t,
        "ranges": [list(r) for r in split.ranges],
        "flow": flow,
        "pool_by_band": dict(sorted(by_band.items())),
        "reference_candidates_by_band": {b: len(v) for b, v in sorted(candidates.items())},
        "reference_by_band": {b: len(v) for b, v in reference.items()},
        "games": games,
        "inputs": dict(sorted(digests.items())),
        "_pool": pool,
        "_band": {h: band(pre[h]["r_end"]) for h in pool},
        "_reference": reference,
    }


def public(c: Mapping[str, Any]) -> dict[str, Any]:
    """A count without its pseudonym lists (they stay in the git-ignored cache)."""
    return {k: v for k, v in c.items() if not k.startswith("_")}


# ---- one game -----------------------------------------------------------------------------------


def lichess_evals(pgn: str) -> list[EngineScore | None]:
    """Lichess's `[%eval]` after each ply, White's point of view: one per clock comment (EXP-0009)."""
    out: list[EngineScore | None] = []
    for c in COMMENT.findall(pgn.partition("\n\n")[2]):
        if "[%clk" not in c:
            continue
        m = EVAL.search(c)
        if not m:
            out.append(None)
        elif m.group(1) == "#":
            out.append(EngineScore(mate=int(m.group(2))))
        else:
            out.append(EngineScore(cp=round(float(m.group(2)) * 100)))
    return out


def standard(pgn: str) -> bool:
    h = dict(HEADER.findall(pgn.partition("\n\n")[0]))
    return h.get("Variant", "Standard") == "Standard" and "FEN" not in h


def head(line: bytes) -> tuple[str, int, str | None, str | None] | None:
    m = LINE_HEAD.match(line)
    if not m:
        return None
    gid, utc, w, b = m.groups()
    return (gid.decode(), int(utc), w.decode() if w else None, b.decode() if b else None)


# ---- the build ----------------------------------------------------------------------------------


Observe = Callable[[ObserveRequest], ObserveResponse]


def start_search() -> GivenSearch:
    s = bridge.evaluate([START_FEN], nodes=START_NODES).searches[0]
    return GivenSearch(fen=s.fen, score=s.score, best_uci=s.best_uci)


class Rows:
    """Observed sides on disk: a unit's into the bucket of its pseudonym's first two hex digits,
    a reference player's into their band's file. One JSON array a line."""

    def __init__(self, root: Path) -> None:
        self.root = root
        (root / "units").mkdir(parents=True, exist_ok=True)
        (root / "reference").mkdir(parents=True, exist_ok=True)
        self.files: dict[Path, Any] = {}

    def write(self, path: Path, row: list[Any]) -> None:
        f = self.files.get(path)
        if f is None:
            f = self.files[path] = path.open("a", encoding="utf-8")
        f.write(json.dumps(row, separators=(",", ":")) + "\n")

    def unit(self, row: list[Any]) -> None:
        self.write(self.root / "units" / f"{row[0][:2]}.jsonl", row)

    def reference(self, b: str, row: list[Any]) -> None:
        self.write(self.root / "reference" / f"{b}.jsonl", row)

    def close(self) -> None:
        for f in self.files.values():
            f.close()
        self.files.clear()


def observe_months(
    split: Split,
    selection: Mapping[str, Any],
    rows: Rows,
    *,
    observe: Observe,
    start: GivenSearch,
    workers: int,
    root: Path | None = None,
) -> dict[str, Any]:
    """Streams the pre and the post month, observes the selected sides and writes each observed
    side as a row `[h, phase, start, id, colour, own rating, opponent rating, {key: [events,
    opportunities, epl]}]`. Returns the counts and the files' sha256."""
    pool = set(selection["_pool"])
    ref_band = {h: b for b, hs in selection["_reference"].items() for h in hs}
    t = split.t_epoch
    counts: dict[str, int] = defaultdict(int)
    for name in ("games_failed", "games_observed", "games_not_standard"):
        counts[name] = 0
    digests: dict[str, str] = {}
    algorithm_ids: set[str] = set()
    taken: dict[tuple[str, str], int] = defaultdict(int)  # (phase, h) -> games sent

    def collect(resp: ObserveResponse, meta: Mapping[str, dict[str, Any]]) -> None:
        algorithm_ids.add(resp.algorithm_id)
        for og in resp.games:
            if og.error:
                counts["games_failed"] += 1
                continue
            counts["games_observed"] += 1
            m = meta[og.id]
            for s in og.sides:
                h = m["sides"][s.color]
                own, opp = m["elos"][s.color]
                keys = {k: [c.events, c.opportunities, abs(c.epl)] for k, c in sorted(s.keys.items())}
                row = [h, m["phase"], m["utc"], m["id"], s.color, own, opp, keys]
                if m["phase"] == "ref":
                    rows.reference(ref_band[h], row)
                else:
                    rows.unit(row)
                counts[f"sides_{m['phase']}"] += 1

    def batches() -> Iterator[tuple[ObserveRequest, dict[str, dict[str, Any]]]]:
        batch: list[ObserveGame] = []
        meta: dict[str, dict[str, Any]] = {}
        for month, phase in ((split.pre, "pre"), (split.post, "post")):
            d = hashlib.sha256()
            last = 0
            for line in lines_of(split.path(month, "games.jsonl", root), d):
                counts[f"lines_{phase}"] += 1
                hd = head(line)
                if hd is None:
                    raise SystemExit(f"{split.rel(month, 'games.jsonl')}: a line without its head")
                gid, utc, w, b = hd
                if utc < last:
                    counts[f"start_inversions_{phase}"] += 1
                    counts[f"start_inversion_max_s_{phase}"] = max(
                        counts[f"start_inversion_max_s_{phase}"], last - utc)
                last = max(last, utc)
                sides: dict[str, tuple[str, str]] = {}  # colour -> (h, phase)
                for color, h in (("white", w), ("black", b)):
                    if h is None:
                        continue
                    if phase == "pre" and utc < t:
                        if h in pool:
                            sides[color] = (h, "pre")
                        elif h in ref_band and taken[("ref", h)] < REF_GAMES:
                            sides[color] = (h, "ref")
                    elif phase == "post" and utc >= t and h in pool:
                        if taken[("post", h)] < POST_READ:
                            sides[color] = (h, "post")
                if not sides:
                    continue
                g = json.loads(line)
                if not standard(g["pgn"]):
                    counts["games_not_standard"] += 1
                    continue
                for h, ph in sides.values():
                    taken[(ph, h)] += 1
                # A game between a unit and a reference player is observed once per role.
                for ph in sorted({ph for _, ph in sides.values()}):
                    mine = {c: h for c, (h, p) in sides.items() if p == ph}
                    uid = f"{month}:{ph}:{gid}"
                    meta[uid] = {
                        "phase": ph, "id": gid, "utc": utc, "sides": mine,
                        "elos": {"white": (g["white_elo"], g["black_elo"]),
                                 "black": (g["black_elo"], g["white_elo"])},
                    }
                    counts[f"games_sent_{ph}"] += 1
                    batch.append(ObserveGame(
                        id=uid, pgn=g["pgn"], base_seconds=g["base_seconds"],
                        increment_seconds=g["increment_seconds"],
                        lichess_evals=lichess_evals(g["pgn"]), sides=sorted(mine),
                        white_rating=g["white_elo"], black_rating=g["black_elo"],
                        termination=g["termination"],
                    ))
                    if len(batch) >= BATCH:
                        yield ObserveRequest(games=batch, searches=[start]), meta
                        batch, meta = [], {}
            digests[split.rel(month, "games.jsonl")] = d.hexdigest()
            log(f"{month} read: {counts[f'lines_{phase}']} lines")
        if batch:
            yield ObserveRequest(games=batch, searches=[start]), meta

    with ThreadPoolExecutor(max_workers=workers) as pool_x:
        pending: list[Any] = []
        for req, meta in batches():
            pending.append((pool_x.submit(observe, req), meta))
            while len(pending) >= 2 * workers:
                fut, mt = pending.pop(0)
                collect(fut.result(), mt)
        for fut, mt in pending:
            collect(fut.result(), mt)
    rows.close()
    if len(algorithm_ids) > 1:
        raise SystemExit(f"the build spans algorithm ids {sorted(algorithm_ids)}")
    return {
        "counts": dict(sorted(counts.items())),
        "inputs": dict(sorted(digests.items())),
        "algorithm_id": next(iter(algorithm_ids), None),
    }


def read_rows(path: Path) -> list[list[Any]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8") as f:
        return [json.loads(line) for line in f]


def sum_epl(rows: Iterable[Sequence[Any]]) -> dict[str, float]:
    out: dict[str, float] = {}
    for r in rows:
        for k, (_, _, epl) in r[7].items():
            out[k] = out.get(k, 0.0) + epl
    return {k: out[k] for k in sorted(out)}


def series_of(rows: Sequence[Sequence[Any]]) -> dict[str, list[dict[str, Any]]]:
    """Per key, one point a game with an opportunity, oldest first."""
    out: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        for k, (e, o, _) in r[7].items():
            if o > 0:
                out[k].append({"played_at": iso(r[2]), "game_id": r[3], "events": e,
                               "opportunities": o})
    return {k: out[k] for k in sorted(out)}


def reference_call(sides: list[dict[str, Any]]) -> dict[str, Any]:
    payload = {"schema_version": "lab-v1", "sides": sides}
    bridge.check("ReferenceRequest", payload)
    out = json.loads(bridge.call_raw(["lab", "reference"], json.dumps(payload),
                                     bridge.variant_env(None)))
    bridge.check("ReferenceResponse", out)
    return out


def build_reference(rows: Rows, call: Callable[[list[dict[str, Any]]], dict[str, Any]]
                    = reference_call) -> dict[str, Any]:
    """Per band, the `cli lab reference` cell (rapid, both sides) of the reference sample's
    pre-month sides, and each key's points lost per game of the cell."""
    cells: dict[str, Any] = {}
    algorithm_ids = set()
    for b in UNIT_BANDS:
        sides = [
            {"player": r[0], "band": b, "time_class": "rapid", "color": r[4],
             "player_rating": r[5], "opponent_rating": r[6],
             "keys": {k: {"events": e, "opportunities": o, "epl": epl}
                      for k, (e, o, epl) in r[7].items() if o > 0}}
            for r in read_rows(rows.root / "reference" / f"{b}.jsonl")
        ]
        if not sides:
            continue
        out = call(sides)
        algorithm_ids.add(out["algorithm_id"])
        both = [c for c in out["cells"] if c["band"] == b and c["time_class"] == "rapid"
                and c["side"] == "both"]
        if len(both) != 1:
            raise SystemExit(f"cli lab reference gave no single {b} rapid cell")
        cell = both[0]
        per_game = {}
        for st in cell["stats"]:
            k = st["metric"].removeprefix("weakness:")
            parts = (st["pooledRate"], st["oppsPerGame"], st["eplPerEvent"])
            per_game[k] = (0.0 if any(x is None for x in parts)
                           else parts[0] * parts[1] * parts[2] * st["nGames"] / cell["games"])
        cells[b] = {"games": cell["games"], "players": len({s["player"] for s in sides}),
                    "stats": {st["metric"]: st for st in cell["stats"]},
                    "epl_per_game": dict(sorted(per_game.items()))}
    if len(algorithm_ids) > 1:
        raise SystemExit(f"the reference spans algorithm ids {sorted(algorithm_ids)}")
    return {"algorithm_id": next(iter(algorithm_ids), None), "bands": cells}


def timeline_call(players: list[dict[str, Any]]) -> dict[str, Any]:
    payload = {"schema_version": "lab-v1", "players": players}
    bridge.check("TimelineRequest", payload)
    out = json.loads(bridge.call_raw(["lab", "timeline"], json.dumps(payload),
                                     bridge.variant_env(None)))
    bridge.check("TimelineResponse", out)
    return out


def outcomes_of(units: list[dict[str, Any]], series: Mapping[str, Mapping[str, list[dict]]],
                call: Callable[[list[dict[str, Any]]], dict[str, Any]] = timeline_call
                ) -> dict[str, dict[str, dict[str, Any]]]:
    """Each unit's state per key from production's timeline (`evaluate_all`, `cli lab timeline`)
    on its pre-month series: what the build stores and the rank reads as `outcomes`."""
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for i in range(0, len(units), CHUNK):
        chunk = units[i : i + CHUNK]
        players = [
            {"id": u["id"], "reference": u["pre"]["player"].get("reference"),
             "series": {k: [{"game_id": game_uuid(p["game_id"]), "played_at": p["played_at"],
                             "events": p["events"], "opportunities": p["opportunities"]}
                            for p in pts] for k, pts in series[u["id"]].items()}}
            for u in chunk
        ]
        resp = call(players)
        for p in resp["players"]:
            out[p["id"]] = {k: {"state": s["state"], "p_imp": s["p_imp"]}
                            for k, s in sorted(p["series"].items())}
    return out


def unit_of(h: str, b: str, rows: list[list[Any]], t: str, reference: Mapping[str, Any] | None
            ) -> tuple[dict[str, Any] | None, str]:
    """One pool player's unit, or None and the rule that left them out."""
    pre = sorted((r for r in rows if r[1] == "pre"), key=lambda r: (r[2], r[3]))
    post = sorted((r for r in rows if r[1] == "post"), key=lambda r: (r[2], r[3]))[:POST]
    if len(pre) < MIN_PRE:
        return None, "fewer_than_30_observed_before_t"
    if len(post) < POST:
        return None, "fewer_than_40_observed_after_t"
    post_epl = sum_epl(post)
    if not any(post_epl.get(k, 0.0) > 0 for k in KEYS):
        return None, "no_points_lost_after_t"
    series = series_of(pre)
    player = {
        "id": h, "now": t, "band": b, "games_in_window": len(pre),
        "series": {k: [{x: p[x] for x in ("played_at", "events", "opportunities")} for p in pts]
                   for k, pts in series.items()},
        "reference": dict(reference) if reference else None,
    }
    unit = {
        "id": h,
        "pre": {"games": len(pre), "last_played_at": iso(pre[-1][2]), "epl": sum_epl(pre),
                "player": player},
        "post": {"games": POST, "first_played_at": iso(post[0][2]), "epl": post_epl,
                 "epl_1_20": sum_epl(post[:20]), "epl_21_40": sum_epl(post[20:])},
    }
    return unit, "unit"


def build_units(split: Split, selection: Mapping[str, Any], rows: Rows,
                reference: Mapping[str, Any], out: Path,
                timeline: Callable[[list[dict[str, Any]]], dict[str, Any]] = timeline_call
                ) -> dict[str, int]:
    """Writes `units.jsonl.gz`, one unit a line, sorted by pseudonym; returns the exclusions."""
    flow: dict[str, int] = defaultdict(int)
    by_band: dict[str, int] = defaultdict(int)
    with gzip.open(out / "units.jsonl.gz", "wt", encoding="utf-8", compresslevel=6) as f:
        for bucket in sorted((rows.root / "units").glob("*.jsonl")):
            per: dict[str, list[list[Any]]] = defaultdict(list)
            for r in read_rows(bucket):
                per[r[0]].append(r)
            units, series = [], {}
            for h in sorted(per):
                b = selection["_band"][h]
                ref = reference["bands"].get(b, {}).get("stats")
                u, why = unit_of(h, b, per[h], split.t, ref)
                flow[why] += 1
                if u is None:
                    continue
                pre = sorted((r for r in per[h] if r[1] == "pre"), key=lambda r: (r[2], r[3]))
                series[h] = series_of(pre)
                units.append(u)
            outcomes = outcomes_of(units, series, timeline) if units else {}
            for u in units:
                u["pre"]["player"]["outcomes"] = outcomes.get(u["id"], {})
                by_band[u["pre"]["player"]["band"]] += 1
                f.write(json.dumps(u, separators=(",", ":"), sort_keys=True) + "\n")
    flow["pool_never_observed"] = len(selection["_pool"]) - sum(flow.values())
    return {**dict(sorted(flow.items())), **{f"units_{b}": n for b, n in sorted(by_band.items())}}


def cache_key(inputs: Mapping[str, str], algorithm_id: str) -> str:
    blob = canonical({"inputs": dict(inputs), "algorithm_id": algorithm_id,
                      "schema": TABLES_SCHEMA, "window_rule": WINDOW_RULE})
    return hashlib.sha256(blob.encode()).hexdigest()[:16]


def build(split: Split, out_root: Path, *, workers: int = 3, observe: Observe | None = None,
          start: GivenSearch | None = None, root: Path | None = None,
          timeline: Callable[[list[dict[str, Any]]], dict[str, Any]] = timeline_call,
          reference: Callable[[list[dict[str, Any]]], dict[str, Any]] = reference_call,
          ) -> Path:
    """Builds the split's tables under `out_root/<split>/<pre>-<post>/<key>/` and returns that
    directory: `units.jsonl.gz`, `reference.json`, `meta.json` and `inputs.sha256`."""
    if split.name not in SPLITS:
        raise SystemExit("only the dev split is built here; a sealed shard opens in --promote")
    t0 = time.monotonic()
    selection = count(split, root)
    log(f"pool {len(selection['_pool'])}, reference "
        f"{sum(len(v) for v in selection['_reference'].values())}")
    base = out_root / split.name / f"{split.pre}-{split.post}"
    staging = base / f".staging-{os.getpid()}"
    if staging.exists():
        shutil.rmtree(staging)
    staging.mkdir(parents=True)
    rows = Rows(staging / "rows")
    observed = observe_months(split, selection, rows, observe=observe or bridge.observe,
                              start=start or start_search(), workers=workers, root=root)
    ref = build_reference(rows, reference)
    (staging / "reference.json").write_text(canonical(ref), encoding="utf-8")
    flow = build_units(split, selection, rows, ref, staging, timeline)
    shutil.rmtree(rows.root)
    inputs = {**selection["inputs"], **observed["inputs"]}
    algorithm_id = observed["algorithm_id"] or ""
    if ref["algorithm_id"] not in (None, algorithm_id):
        raise SystemExit("the reference and the observer ran on different builds")
    meta = {
        "schema": TABLES_SCHEMA,
        "split": split.name, "pre": split.pre, "post": split.post, "t": split.t,
        "ranges": [list(r) for r in split.ranges], "keys": list(KEYS),
        "window_rule": WINDOW_RULE, "algorithm_id": algorithm_id,
        "count": public(selection), "observe": observed["counts"], "units": flow,
        "tables": {name: sha256_file(staging / name)
                   for name in ("units.jsonl.gz", "reference.json")},
        "build_seconds": round(time.monotonic() - t0, 1),
    }
    (staging / "meta.json").write_text(canonical(meta), encoding="utf-8")
    (staging / "inputs.sha256").write_text(
        "".join(f"{v}  external:{k}\n" for k, v in sorted(inputs.items())), encoding="utf-8")
    final = base / cache_key(inputs, algorithm_id)
    if final.exists():
        shutil.rmtree(final)
    staging.rename(final)
    log(f"tables in {final}")
    return final


# ---- reading the tables -------------------------------------------------------------------------


def pool_ids(tables: Path) -> list[str]:
    out = []
    with gzip.open(tables / "units.jsonl.gz", "rt", encoding="utf-8") as f:
        for line in f:
            out.append(json.loads(line)["id"])
    return out


def facts_of(tables: Path, namespace: str, n: int) -> dict[str, Any]:
    """The namespace's `ns2-facts-v1`: its n units from the pool (`ns2.select`), by pseudonym."""
    meta = json.loads((tables / "meta.json").read_text(encoding="utf-8"))
    chosen = set(ns2.select(pool_ids(tables), namespace, n))
    units = []
    with gzip.open(tables / "units.jsonl.gz", "rt", encoding="utf-8") as f:
        for line in f:
            u = json.loads(line)
            if u["id"] in chosen:
                units.append(u)
    return {"schema": ns2.FACTS_SCHEMA, "keys": meta["keys"], "t": meta["t"], "units": units}


# ---- the first run: the controls, then the champion ---------------------------------------------


def lab_step(step: str, payload: dict[str, Any]) -> dict[str, Any]:
    name = step.capitalize()
    bridge.check(f"{name}Request", payload)
    out = json.loads(bridge.call_raw(["lab", step], json.dumps(payload), bridge.variant_env(None)))
    bridge.check(f"{name}Response", out)
    return out


def champion_ranked(players: list[dict[str, Any]],
                    step: Callable[[str, dict[str, Any]], dict[str, Any]] = lab_step
                    ) -> dict[str, Any]:
    """The champion's `cli lab profile` and `cli lab rank` (no pipeline field), in chunks."""
    ranked: list[dict[str, Any]] = []
    algorithm_ids = set()
    for i in range(0, len(players), CHUNK):
        prof = step("profile", {"schema_version": "lab-v1", "players": players[i : i + CHUNK]})
        rk = step("rank", {"schema_version": "lab-v1", "algorithm_id": prof["algorithm_id"],
                           "first_report": False, "players": prof["players"]})
        algorithm_ids.add(rk["algorithm_id"])
        ranked.extend(rk["players"])
    if len(algorithm_ids) != 1:
        raise SystemExit(f"the ranking spans algorithm ids {sorted(algorithm_ids)}")
    return {"algorithm_id": algorithm_ids.pop(), "players": ranked}


def plant_series(facts: Mapping[str, Any], namespace: str, factor: float = 3.0,
                 timeline: Callable[[list[dict[str, Any]]], dict[str, Any]] = timeline_call
                 ) -> tuple[dict[str, Any], dict[str, str], list[str]]:
    """The champion's half of P1 (DESIGN.md, section 5): `ns2.plant`'s facts and keys, with the
    planted key's events in every pre-month series point raised to `factor` times the band's
    75th percentile rate (at least one event a point). A unit with no chance at its planted key
    before t, or no band row for it, cannot carry the signal and is returned apart.

    The states are a function of the series (the build reruns the timeline), so every planted
    unit's `outcomes` are recomputed by `cli lab timeline` on its planted series; the real
    series' states would otherwise survive the planting. A point's game is its player and start
    time (a player starts one game a second)."""
    planted, keys = ns2.plant({**facts, "keys": [k for k in facts["keys"] if k in PLANTABLE]},
                              namespace)
    planted = {**planted, "keys": list(facts["keys"])}
    units, unplantable = [], []
    for u in planted["units"]:
        k = keys[u["id"]]
        player = u["pre"]["player"]
        pts = player["series"].get(k, [])
        row = (player.get("reference") or {}).get(f"weakness:{k}")
        if not pts or row is None:
            unplantable.append(u["id"])
            continue
        rate = min(1.0, factor * row["p75"])
        raised = [{**p, "events": max(p["events"], min(p["opportunities"],
                                                        max(1, math.ceil(rate * p["opportunities"] - 1e-9))))}
                  for p in pts]
        units.append({**u, "pre": {**u["pre"], "player": {
            **player, "series": {**player["series"], k: raised}}}})
    series = {
        u["id"]: {kk: [{**p, "game_id": f"{u['id']}/{p['played_at']}"} for p in pts]
                  for kk, pts in u["pre"]["player"]["series"].items()}
        for u in units
    }
    outcomes = outcomes_of(units, series, timeline) if units else {}
    units = [{**u, "pre": {**u["pre"], "player": {**u["pre"]["player"],
                                                   "outcomes": outcomes.get(u["id"], {})}}}
             for u in units]
    return {**planted, "units": units}, keys, unplantable


def shuffled_focus_values(facts: Mapping[str, Any], ranked: Mapping[str, Any], namespace: str
                          ) -> list[float]:
    """The champion's focus shuffled within the band (a negative control, reported only)."""
    mapping = ns2.shuffle(facts, namespace)
    players = {p["id"]: p for p in ranked["players"]}
    out = []
    for u in facts["units"]:
        focus = ns2.focus_key(players[mapping[u["id"]]])
        out.append(0.0 if focus is None else ns2.top_credit(u["post"]["epl"], focus))
    return out


def ceiling_values(facts: Mapping[str, Any]) -> list[float]:
    """The post window's own top key from games 1 to 20, scored on games 21 to 40 (diagnostic)."""
    keys = facts["keys"]
    return [ns2.credit_of(u["post"]["epl_21_40"], ns2.argmax_keys(u["post"]["epl_1_20"], keys))
            for u in facts["units"]]


def first_run(tables: Path, namespace: str, n: int,
              step: Callable[[str, dict[str, Any]], dict[str, Any]] = lab_step,
              timeline: Callable[[list[dict[str, Any]]], dict[str, Any]] = timeline_call,
              controls_only: bool = False) -> dict[str, Any]:
    """The controls on the namespace's dev units; the champion's NS-2 only when both pass."""
    meta = json.loads((tables / "meta.json").read_text(encoding="utf-8"))
    ref = json.loads((tables / "reference.json").read_text(encoding="utf-8"))
    facts = facts_of(tables, namespace, n)
    problems = ns2.check_facts(facts)
    if problems:
        raise SystemExit("the facts are refused: " + "; ".join(problems[:10]))
    units = [u["id"] for u in facts["units"]]
    out: dict[str, Any] = {
        "schema": "t2-ns2-first-run-v1", "namespace": namespace, "n": len(units),
        "split": meta["split"], "t": meta["t"], "keys": meta["keys"],
        "algorithm_id": meta["algorithm_id"], "tables": meta["tables"],
        "by_band": {b: sum(1 for u in facts["units"] if u["pre"]["player"]["band"] == b)
                    for b in UNIT_BANDS},
    }
    # P1 (the scorer's half) and P2, on the real facts.
    c = ns2.controls(facts, namespace)
    # P1, the champion's half: planted series through the real profile and rank.
    planted, planted_keys, unplantable = plant_series(facts, namespace, timeline=timeline)
    pr = champion_ranked(ns2.profile_players(planted), step)
    p1c = ns2.kpi(planted, pr, [u["id"] for u in planted["units"]])
    p1c_value = sum(p1c) / len(p1c) if p1c else 0.0
    per_key: dict[str, list[float]] = defaultdict(list)
    for u, v in zip(planted["units"], p1c, strict=True):
        per_key[planted_keys[u["id"]]].append(v)
    champion_p1 = {"value": p1c_value, "min": ns2.PLANTED_MIN, "n": len(p1c),
                   "unplantable": len(unplantable), "pass": p1c_value >= ns2.PLANTED_MIN,
                   "planted_keys": list(PLANTABLE),
                   "by_key": {k: {"n": len(v), "detected": sum(v) / len(v)}
                              for k, v in sorted(per_key.items())},
                   "coverage": sum(ns2.coverage_kpi(planted, pr, [u["id"] for u in
                                                               planted["units"]])) / max(1, len(p1c))}
    p1_pass = c["p1_planted"]["pass"] and champion_p1["pass"]
    p2_pass = c["p2_own_past_minus_shuffled"]["pass"]
    out["controls"] = {
        "p1_planted_own_past": c["p1_planted"],
        "p1_planted_champion": champion_p1,
        "p2_own_past_minus_shuffled": c["p2_own_past_minus_shuffled"],
        "bands_of_one": len(c["bands_of_one"]),
        "p1_pass": p1_pass, "p2_pass": p2_pass, "pass": p1_pass and p2_pass,
    }
    if not (p1_pass and p2_pass):
        out["champion"] = None
        out["note"] = "a control failed: NS-2 is void and nothing is compared"
        return out
    if controls_only:
        out["champion"] = None
        out["note"] = "controls only: nothing is compared"
        return out
    ranked = champion_ranked(ns2.profile_players(facts), step)
    champ = ns2.kpi(facts, ranked, units)
    chance = ns2.chance_values(facts)
    band_epl = {b: v["epl_per_game"] for b, v in ref["bands"].items()}
    peer = ns2.peer_values(facts, band_epl)
    own = ns2.own_past_values(facts)
    shuffled = shuffled_focus_values(facts, ranked, namespace)
    ceiling = ceiling_values(facts)
    coverage = ns2.coverage_kpi(facts, ranked, units)
    focus_counts: dict[str, int] = defaultdict(int)
    players = {p["id"]: p for p in ranked["players"]}
    for uid in units:
        focus_counts[ns2.focus_key(players[uid]) or ns2.GENERAL] += 1
    peer_focus = {b: ns2.argmax_keys(v, meta["keys"]) for b, v in band_epl.items()}
    out["champion"] = {
        "algorithm_id": ranked["algorithm_id"],
        "ns2": ns2.summary(champ),
        "ns2_80": ns2.summary(champ, 0.80),
        "coverage": ns2.summary(coverage),
        "focus_counts": dict(sorted(focus_counts.items())),
        "chance": ns2.summary(chance),
        "peer_frequency": ns2.summary(peer),
        "peer_focus_by_band": peer_focus,
        "own_past": ns2.summary(own),
        "ceiling": ns2.summary(ceiling),
        "champion_focus_shuffled": ns2.summary(shuffled),
        "champion_minus_chance": ns2.paired(champ, chance),
        "champion_minus_peer": ns2.paired(champ, peer),
        "champion_minus_peer_80": ns2.paired(champ, peer, 0.80),
        "champion_minus_own_past": ns2.paired(champ, own),
        "discordance_vs_peer": sum(1 for a, b in zip(champ, peer, strict=True) if a != b)
        / len(champ),
    }
    return out


# ---- the command line ---------------------------------------------------------------------------


def round_floats(x: Any, nd: int = 6) -> Any:
    if isinstance(x, float):
        return round(x, nd)
    if isinstance(x, dict):
        return {k: round_floats(v, nd) for k, v in x.items()}
    if isinstance(x, list):
        return [round_floats(v, nd) for v in x]
    return x


def tables_root() -> Path:
    return data_dir() / "t2-ns2"


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="ns2_tables", description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("count")
    c.add_argument("--split", default="dev")
    c.add_argument("--out", type=Path, required=True)
    b = sub.add_parser("build")
    b.add_argument("--split", default="dev")
    b.add_argument("--out", type=Path, required=True)
    b.add_argument("--workers", type=int, default=3)
    f = sub.add_parser("first-run")
    f.add_argument("--tables", type=Path, required=True)
    f.add_argument("--namespace", required=True)
    f.add_argument("--n", type=int, default=2000)
    f.add_argument("--out", type=Path, required=True)
    f.add_argument("--controls-only", action="store_true")
    a = ap.parse_args(argv)
    if a.cmd in ("count", "build") and a.split not in SPLITS:
        raise SystemExit("only the dev split is built here; a sealed shard opens in --promote")
    a.out.mkdir(parents=True, exist_ok=True)
    if a.cmd == "count":
        res = public(count(SPLITS[a.split]))
    elif a.cmd == "build":
        d = build(SPLITS[a.split], tables_root(), workers=a.workers)
        meta = json.loads((d / "meta.json").read_text(encoding="utf-8"))
        res = {"tables": str(d.relative_to(data_dir())), **meta}
        shutil.copy(d / "inputs.sha256", a.out / "inputs.sha256")
    else:
        res = first_run(a.tables, a.namespace, a.n, controls_only=a.controls_only)
    (a.out / "results.json").write_text(canonical(round_floats(res)), encoding="utf-8")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
