"""T2's table builder (rematch_lab.ns2_tables) on a tiny cohort written in a temporary data
directory: two real Lichess games (lab/tests/fixtures/ns2/games.json, names already "?")
replayed between made-up pseudonyms. The count's rules, the windows at t, the reference sample's
cap, the checksums, and a whole build through the real `cli lab observe`, `cli lab reference`
and `cli lab timeline`, whose units the NS-2 scorer accepts."""

from __future__ import annotations

import gzip
import hashlib
import json
from pathlib import Path
from typing import Any

import pytest

from rematch_lab import ns2, ns2_tables as T
from rematch_lab.models import EngineScore, GivenSearch

GAMES = json.loads((Path(__file__).parent / "fixtures" / "ns2" / "games.json").read_text("utf-8"))
SPLIT = T.Split("dev", "cohort", "2026-02", "2026-03", ((0.3, 0.9),))
FEB = 1769904000  # 2026-02-01T00:00:00Z
T0 = SPLIT.t_epoch  # 2026-03-01T00:00:00Z
START = GivenSearch(fen=T.START_FEN, score=EngineScore(cp=20), best_uci="e2e4")


def h(prefix: str, i: int = 0) -> str:
    return f"{prefix}{i:030x}"


A, B = h("80", 1), h("80", 2)  # the pool: fraction 0.5
C = h("81", 3)  # in range, 20 analysed games before t
D = h("82", 4)  # in range, rated 2100
R = h("70", 5)  # a reference player (fraction 0.44), not in the pool
OUT = h("f0", 6)  # outside the range (fraction 0.94): never selected


class Month:
    def __init__(self) -> None:
        self.games: list[str] = []
        self.n = 0

    def game(self, utc: int, white: str | None, black: str | None, which: int = 0) -> None:
        g = GAMES[which % len(GAMES)]
        self.n += 1
        gid = f"g{utc}{self.n:04d}"
        line = {"id": gid, "utc": utc, "base_seconds": g["base_seconds"],
                "increment_seconds": g["increment_seconds"], "white": white, "black": black,
                "white_elo": g["white_elo"], "black_elo": g["black_elo"],
                "white_rating_diff": 0, "black_rating_diff": 0, "result": g["result"],
                "termination": g["termination"], "pgn": g["pgn"]}
        self.games.append(json.dumps(line, separators=(",", ":")))


def player(hh: str, eval_games: int, rating: int) -> str:
    ends = [[FEB + i, f"x{i}", rating, rating] for i in range(5)]
    return json.dumps({"h": hh, "rapid_games": eval_games + 2, "eval_games": eval_games,
                       "bullet": 0, "blitz": 0, "classical": 0, "first": ends, "last": ends},
                      separators=(",", ":"))


def write_cohort(root: Path) -> None:
    pre, post = Month(), Month()
    for i in range(32):  # A and B: 32 games before t, colours alternating
        pre.game(FEB + 3600 * i, *((A, B) if i % 2 else (B, A)), which=i)
    for i in range(20):
        pre.game(FEB + 3600 * i + 60, C, None)
    for i in range(35):  # R: 35 games, capped at REF_GAMES
        pre.game(FEB + 7200 * i + 30, R, None, which=i)
    for i in range(31):
        pre.game(FEB + 3600 * i + 90, D, OUT)
    # A game that started before t but ended in March, so it is in March's file: not after t.
    post.game(T0 - 30, A, B)
    for i in range(50):
        post.game(T0 + 3600 * i, *((A, B) if i % 2 else (B, A)), which=i + 1)
    for i in range(41):
        post.game(T0 + 3600 * i + 90, D, None)
    files = {
        "2026-02": (pre, [player(A, 32, 1500), player(B, 32, 1450), player(C, 20, 1500),
                          player(D, 31, 2100), player(R, 35, 1200), player(OUT, 31, 1500)]),
        "2026-03": (post, [player(A, 51, 1500), player(B, 51, 1450), player(D, 41, 2100),
                           player(OUT, 41, 1500)]),
    }
    for month, (m, players) in files.items():
        d = root / "cohort" / month
        d.mkdir(parents=True)
        (d / "games.jsonl").write_text("\n".join(m.games) + "\n", encoding="utf-8")
        (d / "players.jsonl").write_text("\n".join(players) + "\n", encoding="utf-8")


@pytest.fixture
def cohort(tmp_path: Path) -> Path:
    write_cohort(tmp_path)
    return tmp_path


# ---- the pieces ---------------------------------------------------------------------------------


def test_fraction_band_and_head() -> None:
    assert T.fraction(A) == 0.5 and T.in_split(A, SPLIT) and not T.in_split(OUT, SPLIT)
    assert [T.band(r) for r in (899, 900, 1299, 1700, 1999, 2000)] == [
        "B0", "B1", "B1", "B3", "B3", "B4"]
    line = b'{"id":"abc","utc":12,"base_seconds":600,"increment_seconds":0,"white":null,"black":"' \
        + B.encode() + b'","white_elo":1}'
    assert T.head(line) == ("abc", 12, None, B)
    assert T.head(b'{"nope":1}') is None


def test_evals_and_standard() -> None:
    evals = T.lichess_evals(GAMES[0]["pgn"])
    assert evals and all(e is None or e.cp is not None or e.mate is not None for e in evals)
    assert T.standard(GAMES[0]["pgn"])
    assert not T.standard('[Variant "Chess960"]\n\n1. e4')
    assert not T.standard('[FEN "8/8/8/8/8/8/8/8 w - - 0 1"]\n\n1. e4')


def test_lines_of_hashes_every_byte(tmp_path: Path) -> None:
    p = tmp_path / "x.jsonl"
    data = b"a\nbb\n" * 10 + b"tail"
    p.write_bytes(data)
    d = hashlib.sha256()
    assert b"".join(T.lines_of(p, d)) == data
    assert d.hexdigest() == hashlib.sha256(data).hexdigest() == T.sha256_file(p)


def test_count_reads_the_players_files_only(cohort: Path) -> None:
    c = T.count(SPLIT, cohort)
    assert c["_pool"] == [A, B]
    assert c["flow"] == {"in_range_pre": 5, "pre_30_analysed": 4, "and_post_40_analysed": 3,
                         "and_below_2000": 2}
    assert c["_reference"] == {"B1": [R], "B2": [C]}  # outside the pool, at least 10 games
    assert set(c["inputs"]) == {"cohort/2026-02/players.jsonl", "cohort/2026-03/players.jsonl"}
    assert "_pool" not in T.public(c)


def row(phase: str, utc: int, epl: float = 0.1) -> list[Any]:
    return [A, phase, utc, f"g{utc}", "white", 1500, 1500, {"W5": [1, 1, epl], "W6": [0, 1, 0.0]}]


def test_unit_windows_and_exclusions() -> None:
    pre = [row("pre", T0 - 100 - i) for i in range(30)]
    post = [row("post", T0 + 1000 - i, epl=float(i)) for i in range(45)]
    u, why = T.unit_of(A, "B2", pre + post, SPLIT.t, None)
    assert why == "unit" and u is not None
    assert u["post"]["games"] == 40 and u["pre"]["games"] == 30
    # The first 40 after t by start time are the 40 latest i: 5..44.
    assert u["post"]["epl"]["W5"] == pytest.approx(sum(range(5, 45)))
    assert u["post"]["first_played_at"] == T.iso(T0 + 1000 - 44)
    assert len(u["pre"]["player"]["series"]["W5"]) == 30
    assert T.unit_of(A, "B2", pre[:29] + post, SPLIT.t, None) == (
        None, "fewer_than_30_observed_before_t")
    assert T.unit_of(A, "B2", pre + post[:39], SPLIT.t, None) == (
        None, "fewer_than_40_observed_after_t")
    zero = [row("post", T0 + i, epl=0.0) for i in range(40)]
    assert T.unit_of(A, "B2", pre + zero, SPLIT.t, None) == (None, "no_points_lost_after_t")


def test_plant_series_raises_the_planted_key() -> None:
    pts = [{"played_at": "2026-02-02T00:00:00Z", "events": 0, "opportunities": 10}] * 30
    ref = {f"weakness:{k}": {"p75": 0.1} for k in T.KEYS}
    units = []
    for i in range(4):
        u = {"id": f"u{i}", "pre": {"games": 30, "last_played_at": "2026-02-28T00:00:00Z",
                                    "epl": {"W5": 1.0},
                                    "player": {"id": f"u{i}", "now": SPLIT.t, "band": "B1",
                                               "games_in_window": 30, "reference": ref,
                                               "series": {k: pts for k in T.KEYS}}},
             "post": {"games": 40, "first_played_at": SPLIT.t, "epl": {"W6": 1.0}}}
        units.append(u)
    facts = {"schema": ns2.FACTS_SCHEMA, "keys": list(T.KEYS), "t": SPLIT.t, "units": units}
    seen: dict[str, Any] = {}

    def timeline(players: list[dict[str, Any]]) -> dict[str, Any]:
        # The planted series, not the real ones, go to the timeline; each point has a game id
        # shared by the keys of the same game.
        for p in players:
            seen[p["id"]] = p["series"]
        return {"players": [{"id": p["id"], "series": {
            k: {"state": "active" if any(x["events"] for x in pts) else "not_an_issue",
                "p_imp": None} for k, pts in p["series"].items()}} for p in players]}

    for u in units:  # stale states from the real series must not survive the planting
        u["pre"]["player"]["outcomes"] = {k: {"state": "resolved", "p_imp": None} for k in T.KEYS}
    planted, keys, unplantable = T.plant_series(facts, "T2/test", timeline=timeline)
    assert not unplantable and ns2.check_facts(planted) == []
    assert set(keys.values()) <= set(T.PLANTABLE)  # only keys the champion can rank
    for u in planted["units"]:
        k = keys[u["id"]]
        assert all(p["events"] == 3 for p in u["pre"]["player"]["series"][k])  # 3 x 0.1 x 10
        assert u["post"]["epl"][k] > max(v for kk, v in u["post"]["epl"].items() if kk != k)
        other = next(x for x in T.KEYS if x != k)
        assert all(p["events"] == 0 for p in u["pre"]["player"]["series"][other])
        assert u["pre"]["player"]["outcomes"][k]["state"] == "active"
        assert u["pre"]["player"]["outcomes"][other]["state"] == "not_an_issue"
        ids = [[x["game_id"] for x in seen[u["id"]][kk]] for kk in (k, other)]
        assert ids[0] == ids[1] and len(set(ids[0])) == 1  # one game a timestamp, every key
    units[0]["pre"]["player"]["series"] = {}
    assert T.plant_series(facts, "T2/test", timeline=timeline)[2] == ["u0"]


def test_only_the_dev_split_is_built(tmp_path: Path) -> None:
    sealed = T.Split("sealed", "x", "2026-08", "2026-09", ((0.0, 0.3),))
    with pytest.raises(SystemExit):
        T.build(sealed, tmp_path)
    with pytest.raises(SystemExit):
        T.main(["count", "--split", "sealed", "--out", str(tmp_path)])


# ---- a whole build, through the real cli --------------------------------------------------------


def test_build_end_to_end(cohort: Path, tmp_path: Path) -> None:
    out = T.build(SPLIT, tmp_path / "t2", workers=2, start=START, root=cohort)
    meta = json.loads((out / "meta.json").read_text("utf-8"))
    assert meta["units"]["unit"] == 2 and meta["units"]["units_B2"] == 2
    obs = meta["observe"]
    assert obs["games_failed"] == 0
    # A and B: 32 games before t; after t, the one that started before t is skipped and 48 of
    # the 50 are read. R: its first 30 of 35. D (2100) and C (20 games) are never read.
    assert obs["games_sent_pre"] == 32 and obs["games_sent_post"] == 48
    assert obs["games_sent_ref"] == 50  # and C's 20, a reference player of B2
    assert obs["sides_pre"] == 64 and obs["sides_post"] == 96 and obs["sides_ref"] == 50
    # Every source file's checksum, taken while it was read.
    lines = (out / "inputs.sha256").read_text("utf-8").splitlines()
    assert len(lines) == 4
    for ln in lines:
        digest, name = ln.split("  external:")
        assert digest == T.sha256_file(cohort / name)
    assert meta["tables"]["units.jsonl.gz"] == T.sha256_file(out / "units.jsonl.gz")
    ref = json.loads((out / "reference.json").read_text("utf-8"))
    assert set(ref["bands"]) == {"B1", "B2"} and ref["bands"]["B1"]["games"] == 30
    # The units are what the scorer reads, and their profile facts end before t.
    facts = T.facts_of(out, "T2/test", 10)
    assert ns2.check_facts(facts) == []
    assert [u["id"] for u in facts["units"]] == [A, B]
    for u in facts["units"]:
        p = u["pre"]["player"]
        assert p["now"] == SPLIT.t and p["games_in_window"] == 32
        assert all(x["played_at"] < SPLIT.t for pts in p["series"].values() for x in pts)
        assert set(p["outcomes"]) <= set(T.KEYS) and p["outcomes"]
        assert u["post"]["first_played_at"] == SPLIT.t  # the game at t - 30 s is not after t
        assert set(u["post"]["epl"]) <= set(T.KEYS)
    # A second build of the same inputs is the same cache entry, byte for byte.
    again = T.build(SPLIT, tmp_path / "t2", workers=1, start=START, root=cohort)
    assert again == out
    with gzip.open(again / "units.jsonl.gz", "rt") as f:
        assert len(f.readlines()) == 2


def test_first_run_reports_controls_and_voids_on_failure(cohort: Path, tmp_path: Path) -> None:
    out = T.build(SPLIT, tmp_path / "t2", workers=1, start=START, root=cohort)
    res = T.first_run(out, "T2/test", 10)
    c = res["controls"]
    assert res["n"] == 2
    assert c["pass"] == (c["p1_pass"] and c["p2_pass"])
    # Two players replaying the same two games: their pasts are alike, so P2 cannot clear 0.
    assert not c["p2_pass"] and res["champion"] is None


# ---- which keys the champion can rank (P1's planting) -------------------------------------------

REPO = Path(__file__).resolve().parents[2]
PEER = REPO / "backend" / "crates" / "profile" / "src" / "peer_benchmark.rs"
PRIORITY = REPO / "backend" / "crates" / "profile-core" / "src" / "stats" / "priority.rs"


def wire(variant: str) -> str:
    """`W4Missed` -> `W4.missed`, `W9a` -> `W9a` (WeaknessKey's wire names)."""
    import re

    m = re.fullmatch(r"(W\d+)([A-Z][a-z]+)?|(W\d+[a-z])", variant)
    assert m, variant
    return m.group(3) or (f"{m.group(1)}.{m.group(2).lower()}" if m.group(2) else m.group(1))


def test_plantable_is_productions_rule() -> None:
    """PLANTABLE is the eval-only keys the default benchmark compares: `is_peer_comparable`'s
    weakness arm, plus the keys `model_baseline` serves (ADR 0080, ADR 0101)."""
    import re

    if not (PEER.is_file() and PRIORITY.is_file()):
        pytest.skip("the backend sources are not in this checkout")
    arm = re.search(r"MetricId::Weakness\(k\) => \{\s*matches!\(\s*k,\s*([^)]*)\)",
                    PEER.read_text("utf-8"))
    assert arm
    peer = {wire(v.strip().removeprefix("W::")) for v in arm.group(1).split("|")}
    model = re.search(r"pub fn model_baseline\(.*?if key != WeaknessKey::(\w+)",
                      PRIORITY.read_text("utf-8"), re.S)
    assert model
    assert peer == set(T.PEER_COMPARABLE)
    assert {wire(model.group(1))} == set(T.MODEL_BASELINE)
    assert T.PLANTABLE == tuple(k for k in T.KEYS if k in peer | {wire(model.group(1))})
    assert "W6" not in T.PLANTABLE and "W7.prep" not in T.PLANTABLE
