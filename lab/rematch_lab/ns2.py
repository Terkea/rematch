"""T2, NS-2 on real Lichess games (ADR 0119's proxy, ADR 0120's ladder).

The design, with the cost and the power: `lab/benchmarks/ns2/DESIGN.md`.

NS-2 asks, for each player at a time T, whether the focus Rematch would give from the games
before T is one of the two keys that cost the player the most points in their next 40 games.
This module scores that from tables that are already analysed: per player, the points lost per
key over the next 40 games (`post.epl`, each key's `epl` summed over the games, with the
production attribution of `observe_game`) and the profile facts from the games before T
(`pre.player`, a `PlayerFacts` for `cli lab profile`). It runs no engine and reads no dump.

The rules (DESIGN.md, section 1):

- **A source** is a key with points lost above 0 in the next 40 games. Keys are compared, never
  summed: `epl` outside `EPL_PRECEDENCE` overlaps the precedence keys' (ADR-R2-4 section 8).
- **Top two, with ties shared.** Let v2 be the second-largest value among the sources. A key
  above v2 has credit 1; the keys equal to v2 share the slots left, so each has
  (2 - #above) / #equal, the expected credit under a uniform tie-break. Every other key has 0.
- **The focus** is the first focus `cli lab rank` returns, with its variant: `focuses` carries
  only the id (`W4`), so the key is read from the first ranked weakness that `select_focuses`
  would take (confidence at least 0.7, state emerging, active, improving or relapsed, not W12),
  and checked against `focuses[0]`. `general` (no focus) scores 0, so a spec cannot gain NS-2
  by abstaining; `ns2_coverage` reports how often it gives a focus.
- **Baselines.** Uniform chance: the mean credit over the eligible keys (2 / K when at least two
  keys are sources). A ranker with tied keys (peer frequency, own past) scores the mean credit
  over its tied keys.

The leakage seam: `profile_players` hands the profile stage `pre.player` only; `check_facts`
refuses facts whose games before T are not all before T, or whose next games are not 40 games
at or after T.

`kpi` and `coverage_kpi` are the tournament's hooks (`tournament.KPI_HOOKS`): a plan names
`ns2` (sense max) and the harness computes it from the analysis and the ranking.

Standard library only.
"""

from __future__ import annotations

import hashlib
import math
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from . import stats

FACTS_SCHEMA = "ns2-facts-v1"
KPI = "ns2"
COVERAGE_KPI = "ns2_coverage"
SENSE = "max"

#: The 17 rankable keys (`profile-core` `RANKABLE`), as the lab writes them.
RANKABLE_KEYS: tuple[str, ...] = (
    "W1", "W2", "W3.shallow", "W3.deep", "W4.missed", "W4.allowed", "W5", "W6", "W7.traps",
    "W7.prep", "W8.basics", "W8.advanced", "W9a", "W9b", "W9c", "W10", "W11",
)
#: The keys whose detectors need no enrichment (`bench::observe::EVAL_ONLY_KEYS`): what Lichess's
#: own `[%eval]` can measure, and the key set of T2's first stage (DESIGN.md, section 2).
EVAL_ONLY_KEYS: tuple[str, ...] = (
    "W4.missed", "W4.allowed", "W5", "W6", "W7.traps", "W7.prep", "W9a", "W9b",
)
TOP = 2
POST_GAMES = 40
MIN_PRE_GAMES = 30  # `priority::MIN_GAMES`: fewer and nothing can rank
FOCUS_MIN_CONFIDENCE = 0.7  # `ai::validator::focus::FOCUS_MIN_CONFIDENCE`
FOCUS_STATES = frozenset({"emerging", "active", "improving", "relapsed"})
GENERAL = "general"

#: The positive controls' thresholds (DESIGN.md, section 5).
PLANTED_MIN = 0.95


# ---- one player ---------------------------------------------------------------------------------


def _finite_nonneg(epl: Mapping[str, float]) -> None:
    for k, v in epl.items():
        if not (isinstance(v, (int, float)) and math.isfinite(v) and v >= 0):
            raise ValueError(f"points lost for {k} must be finite and at least 0, not {v!r}")


def top_credit(epl: Mapping[str, float], key: str, top: int = TOP) -> float:
    """The key's share of the top `top` sources of points lost, ties shared (module rules)."""
    _finite_nonneg(epl)
    mine = epl.get(key, 0.0)
    if mine <= 0:
        return 0.0
    sources = sorted((v for v in epl.values() if v > 0), reverse=True)
    if len(sources) <= top:
        return 1.0
    cut = sources[top - 1]
    if mine > cut:
        return 1.0
    if mine < cut:
        return 0.0
    above = sum(1 for v in sources if v > cut)
    equal = sum(1 for v in sources if v == cut)
    return (top - above) / equal


def credit_of(epl: Mapping[str, float], keys: Sequence[str], top: int = TOP) -> float:
    """A ranker that names `keys` (tied): the mean credit over them; no key scores 0."""
    if not keys:
        return 0.0
    return sum(top_credit(epl, k, top) for k in keys) / len(keys)


def chance(epl: Mapping[str, float], keys: Sequence[str], top: int = TOP) -> float:
    """Uniform chance: a focus drawn uniformly from `keys`. It is min(top, sources) / K."""
    if not keys:
        raise ValueError("chance needs at least one eligible key")
    return credit_of(epl, keys, top)


def argmax_keys(values: Mapping[str, float], keys: Sequence[str]) -> list[str]:
    """The keys of `keys` with the largest value above 0, every tied one (sorted); none when no
    value is above 0."""
    best = max((values.get(k, 0.0) for k in keys), default=0.0)
    if not best > 0:
        return []
    return sorted(k for k in keys if values.get(k, 0.0) == best)


# ---- the focus from `cli lab rank` --------------------------------------------------------------


def ranked_key(w: Mapping[str, Any]) -> str:
    """A RankedWeakness's key: `W4` with variant `missed` is `W4.missed`."""
    variant = w.get("variant")
    return f"{w['id']}.{variant}" if variant else str(w["id"])


def focus_key(player: Mapping[str, Any]) -> str | None:
    """The player's focus with its variant, or None for the general focus (module rules)."""
    focuses = player.get("focuses") or [GENERAL]
    if focuses[0] == GENERAL:
        return None
    for w in sorted(player.get("ranked", []), key=lambda w: w["rank"]):
        if (
            w["confidence"] >= FOCUS_MIN_CONFIDENCE
            and w["id"] != "W12"
            and w["state"] in FOCUS_STATES
        ):
            if w["id"] != focuses[0]:
                raise ValueError(
                    f"{player.get('id')}: the first focus {focuses[0]} is not the first "
                    f"qualifying ranked weakness {w['id']}"
                )
            return ranked_key(w)
    raise ValueError(f"{player.get('id')}: the focus {focuses[0]} is not among the ranked")


# ---- the facts ----------------------------------------------------------------------------------


def check_facts(facts: Mapping[str, Any]) -> list[str]:
    """What is wrong with an analysis's facts; [] when they can be scored without leakage."""
    out: list[str] = []
    if facts.get("schema") != FACTS_SCHEMA:
        return [f"the facts' schema is {FACTS_SCHEMA}"]
    keys = facts.get("keys", [])
    if not keys or any(k not in RANKABLE_KEYS for k in keys) or len(set(keys)) != len(keys):
        out.append("keys are distinct rankable keys")
    t = facts.get("t")
    if not isinstance(t, str) or not t:
        out.append("t, the split time, is set")
        return out
    seen: set[str] = set()
    for u in facts.get("units", []):
        uid = u.get("id")
        if uid in seen:
            out.append(f"{uid}: a player is one unit")
        seen.add(uid)
        pre, post = u.get("pre", {}), u.get("post", {})
        if pre.get("games", 0) < MIN_PRE_GAMES:
            out.append(f"{uid}: fewer than {MIN_PRE_GAMES} games before t")
        if not (pre.get("last_played_at") or "") < t:
            out.append(f"{uid}: a game before t is not before t")
        if post.get("games") != POST_GAMES:
            out.append(f"{uid}: the next games are not {POST_GAMES}")
        if not t <= (post.get("first_played_at") or ""):
            out.append(f"{uid}: a next game is before t")
        player = pre.get("player", {})
        if player.get("id") != uid:
            out.append(f"{uid}: the profile facts are another player's")
        if (player.get("now") or "") > t:
            out.append(f"{uid}: the profile's now is after t")
        epl = post.get("epl", {})
        if any(k not in keys for k in epl):
            out.append(f"{uid}: points lost on a key outside the facts' keys")
        try:
            _finite_nonneg(epl)
        except ValueError as e:
            out.append(f"{uid}: {e}")
            continue
        if not any(v > 0 for v in epl.values()):
            out.append(f"{uid}: no points lost in the next games (not a qualifying player)")
    return out


def profile_players(facts: Mapping[str, Any]) -> list[dict[str, Any]]:
    """The profile stage's input: each unit's facts from before t, and nothing after it."""
    problems = check_facts(facts)
    if problems:
        raise ValueError("; ".join(problems))
    return [dict(u["pre"]["player"]) for u in facts["units"]]


def _units(facts: Mapping[str, Any]) -> dict[str, Mapping[str, Any]]:
    return {u["id"]: u for u in facts["units"]}


# ---- the KPI hooks ------------------------------------------------------------------------------


def kpi(facts: Mapping[str, Any], ranked: Mapping[str, Any], units: Sequence[str]) -> list[float]:
    """NS-2 a unit, in `units`' order: the credit of the spec's focus in that unit's next games."""
    problems = check_facts(facts)
    if problems:
        raise ValueError("; ".join(problems))
    by_unit = _units(facts)
    players = {p["id"]: p for p in ranked["players"]}
    out = []
    for uid in units:
        focus = focus_key(players[uid])
        epl = by_unit[uid]["post"]["epl"]
        out.append(0.0 if focus is None else top_credit(epl, focus))
    return out


def coverage_kpi(
    facts: Mapping[str, Any], ranked: Mapping[str, Any], units: Sequence[str]
) -> list[float]:
    """1 a unit with a focus, 0 a unit with the general one."""
    players = {p["id"]: p for p in ranked["players"]}
    return [0.0 if focus_key(players[uid]) is None else 1.0 for uid in units]


# ---- baselines and controls ---------------------------------------------------------------------


def chance_values(facts: Mapping[str, Any]) -> list[float]:
    keys = facts["keys"]
    return [chance(u["post"]["epl"], keys) for u in facts["units"]]


def peer_values(
    facts: Mapping[str, Any], band_epl_per_game: Mapping[str, Mapping[str, float]]
) -> list[float]:
    """The peer-frequency ranker (ADR 0119): the key the player's band loses most points to per
    game, from the reference built before t (`band_epl_per_game[band][key]`)."""
    keys = facts["keys"]
    return [
        credit_of(
            u["post"]["epl"],
            argmax_keys(band_epl_per_game[u["pre"]["player"]["band"]], keys),
        )
        for u in facts["units"]
    ]


def own_past_values(
    facts: Mapping[str, Any], focus_of: Mapping[str, str] | None = None
) -> list[float]:
    """The own-past ranker: the key the player lost most points to before t (`pre.epl`).

    `focus_of` maps a unit to the unit whose past is used; the shuffled control passes
    `shuffle(facts, ...)`."""
    keys = facts["keys"]
    by_unit = _units(facts)
    out = []
    for u in facts["units"]:
        donor = by_unit[(focus_of or {}).get(u["id"], u["id"])]
        out.append(credit_of(u["post"]["epl"], argmax_keys(donor["pre"]["epl"], keys)))
    return out


def _rank_hash(namespace: str, uid: str) -> str:
    return hashlib.sha256(f"{namespace}\x00{uid}".encode()).hexdigest()


def shuffle(facts: Mapping[str, Any], namespace: str) -> dict[str, str]:
    """A deterministic derangement within each band: units ordered by sha256(namespace, id),
    each takes the next one's past (the last the first). A band of one keeps its own, and is
    reported by `controls` so it can be left out."""
    bands: dict[str, list[str]] = {}
    for u in facts["units"]:
        bands.setdefault(u["pre"]["player"]["band"], []).append(u["id"])
    out: dict[str, str] = {}
    for ids in bands.values():
        ids = sorted(ids, key=lambda i: _rank_hash(namespace, i))
        for i, uid in enumerate(ids):
            out[uid] = ids[(i + 1) % len(ids)]
    return out


def select(ids: Iterable[str], namespace: str, n: int) -> list[str]:
    """A namespace's units from a pool: the n ids with the smallest sha256(namespace, id). It
    depends on no game, rating or result, so it cannot pick players by how they did."""
    return sorted(ids, key=lambda i: _rank_hash(namespace, i))[:n]


def plant(
    facts: Mapping[str, Any], namespace: str, margin: float = 1.0
) -> tuple[dict[str, Any], dict[str, str]]:
    """The planted-signal control's facts: each unit gets a key drawn from the facts' keys by
    sha256(namespace, id), whose points lost before and after t are raised `margin` above the
    unit's largest other key. Returns the planted facts and each unit's planted key. Any ranker
    that reads the player's own losses must find it; one that scores below `PLANTED_MIN` on
    these facts has a join, window or key-mapping fault (DESIGN.md, section 5)."""
    keys = list(facts["keys"])
    planted: dict[str, str] = {}
    units = []
    for u in facts["units"]:
        k = keys[int(_rank_hash(namespace, u["id"]), 16) % len(keys)]
        planted[u["id"]] = k
        pre_epl = dict(u["pre"]["epl"])
        post_epl = dict(u["post"]["epl"])
        pre_epl[k] = max(pre_epl.values(), default=0.0) + margin
        post_epl[k] = max(post_epl.values(), default=0.0) + margin
        units.append(
            {**u, "pre": {**u["pre"], "epl": pre_epl}, "post": {**u["post"], "epl": post_epl}}
        )
    return {**facts, "units": units}, planted


# ---- summaries ----------------------------------------------------------------------------------


def summary(values: Sequence[float], level: float = 0.95) -> dict[str, float]:
    """The mean of the units' values with its normal interval (the units are players, one value
    each, mostly 0 or 1; the fractional ones are ties)."""
    n = len(values)
    if n < 2:
        raise ValueError("a summary needs at least two units")
    m = sum(values) / n
    sd = math.sqrt(sum((v - m) ** 2 for v in values) / (n - 1))
    half = stats.z_of(level) * sd / math.sqrt(n)
    return {"value": m, "lo": m - half, "hi": m + half, "n": n, "level": level}


def paired(a: Sequence[float], b: Sequence[float], level: float = 0.95) -> dict[str, float]:
    """a minus b, unit by unit, with the normal interval of the mean difference."""
    if len(a) != len(b):
        raise ValueError("a paired difference needs the same units on both sides")
    return summary([x - y for x, y in zip(a, b, strict=True)], level)


def controls(facts: Mapping[str, Any], namespace: str, level: float = 0.95) -> dict[str, Any]:
    """The two controls that must pass before T2 compares any spec (DESIGN.md, section 5):

    - P1, planted signal: the own-past ranker on `plant(facts)` scores at least `PLANTED_MIN`
      (the pipeline joins each player's past to their own future, on the right keys);
    - P2, real signal: on the real facts the own-past ranker beats the same ranker with pasts
      shuffled within the band, the paired interval wholly above 0 (a player's own losses carry
      information about their next games; EXP-0009's level reliabilities say they should).
    The champion's own run is scored against `PLANTED_MIN` on the planted facts by the
    tournament's analysis, through the real profile and rank."""
    planted, _ = plant(facts, namespace)
    p1 = sum(own_past_values(planted)) / len(planted["units"])
    mapping = shuffle(facts, namespace)
    alone = sorted(uid for uid, donor in mapping.items() if uid == donor)
    keep = [i for i, u in enumerate(facts["units"]) if u["id"] not in alone]
    own = own_past_values(facts)
    shuffled = own_past_values(facts, mapping)
    p2 = paired([own[i] for i in keep], [shuffled[i] for i in keep], level)
    return {
        "p1_planted": {"value": p1, "min": PLANTED_MIN, "pass": p1 >= PLANTED_MIN},
        "p2_own_past_minus_shuffled": {**p2, "pass": p2["lo"] > 0},
        "bands_of_one": alone,
        "pass": p1 >= PLANTED_MIN and p2["lo"] > 0,
    }
