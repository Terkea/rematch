"""The clean-player generator with every key production can rank (`rematch_lab.generators`).

Pure: no cli. The check against production's `RANKABLE` reads `backend/` and is skipped where the
lab runs without the repository (the CI image)."""

from __future__ import annotations

import json
import math
import re
from pathlib import Path

import numpy as np
import pytest

from rematch_lab import bridge, generators as gen
from rematch_lab.models import ProfileRequest

REPO = gen.LAB_ROOT.parent
CONSTANTS = REPO / "backend" / "crates" / "profile-core" / "src" / "constants.rs"
TYPES = REPO / "backend" / "crates" / "profile-core" / "src" / "types.rs"
NS = "test-generators"


def production_rankable() -> list[str]:
    if not CONSTANTS.exists() or not TYPES.exists():
        pytest.skip("the backend sources are not in this checkout")
    body = re.search(r"pub const RANKABLE: \[WeaknessKey; 17\] = \[(.*?)\];", CONSTANTS.read_text(), re.S)
    assert body
    idents = re.findall(r"\w+", body.group(1))
    names = dict(re.findall(r"(W\w+) => \"(W[\w.]+)\"", TYPES.read_text()))
    return [names[i] for i in idents]


def test_rankable_is_productions() -> None:
    assert list(gen.RANKABLE) == production_rankable()


def test_every_rankable_key_is_live_or_dead_with_a_reason() -> None:
    live, dead = set(gen.LIVE), set(gen.DEAD)
    assert live.isdisjoint(dead)
    assert live | dead == set(gen.RANKABLE)
    assert len(live) == 7 and len(dead) == 10
    assert list(gen.live_keys()) == list(gen.LIVE)
    assert all(reason.startswith("no peer row") for reason in gen.DEAD.values())


def test_the_exp0002_keys_keep_its_design() -> None:
    """On EXP-0002's five keys the generator is EXP-0013's clean arm's scheme."""
    g = gen.exp0002()
    for key, k in g.KEYS.items():
        s = gen.live_keys()[key]
        assert s.chances == tuple(k["chances"]) and s.per_game == k["per_game"]
        assert s.peer == k["peer"]
        for b in gen.BANDS:
            assert s.rate[b] == g.peer_rate(key, b)
            assert gen.benchmark_row(s, b) == g.stat(key, g.peer_rate(key, b), peer=k["peer"])


def test_the_measured_rows_are_served_rows() -> None:
    ref = json.loads(gen.REFERENCE_FILE.read_text(encoding="utf-8"))
    for key in gen.MEASURED:
        for b in gen.BANDS:
            row = ref["rows"][key][b]
            assert not row["low_sample"] and row["n_players"] >= 10
            assert 0 < row["pooled_rate"] < 1 and row["epl_per_event"] > 0
    assert gen.live_keys()["W9a"].chances == ("one",)
    assert gen.live_keys()["W4.allowed"].chances[0] == "poisson"


def test_every_live_key_gets_chances_and_a_benchmark_row() -> None:
    for band in gen.BANDS:
        data = gen.simulate_cell(NS, band, "none", players=20, games=30)
        assert set(data) == set(gen.LIVE)
        f = gen.facts(band, "p", data, 0, 30)
        assert set(f.series) == set(gen.LIVE)
        for key in gen.LIVE:
            assert len(f.series[key]) == 30 and data[key][0].sum() > 0, key
            row = (
                f.model_reference[key] if key == "W5" else (f.reference or {})[f"weakness:{key}"]
            )
            assert row.pooled_rate is not None and 0 < row.pooled_rate < 1
            assert row.epl_per_event is not None and row.epl_per_event > 0
        assert not set(gen.DEAD) & set(f.series)
        assert set(f.reference or {}) == {f"weakness:{k}" for k in gen.LIVE if k != "W5"}
        assert set(f.model_reference) == {"W5"}


@pytest.mark.parametrize("disp", gen.DISPERSIONS)
def test_a_clean_player_is_centred_on_the_peers(disp: str) -> None:
    for band in gen.BANDS:
        data = gen.simulate_cell(NS, band, disp, players=400, games=60)
        for key, spec in gen.live_keys().items():
            assert gen.true_rate(spec, band, 1.0) == pytest.approx(spec.rate[band], rel=1e-12)
            c, e = data[key][0].sum(), data[key][1].sum()
            p = spec.rate[band]
            # Players are independent; within a player the design effect is at most 1.5 per game
            # (EXP-0002), so 5 standard errors at that effect is a loose, sure bound.
            se = math.sqrt(p * (1 - p) / c * (gen.exp0002().DESIGN_EFFECT if disp != "none" else 1))
            assert abs(e / c - p) < 5 * se, (band, disp, key, e / c, p)


def test_the_facts_validate_against_the_lab_schema() -> None:
    players = [f for _, f in gen.clean_players(NS, players_per_cell=2, checkpoints=(30, 60))]
    assert len(players) == len(gen.BANDS) * len(gen.DISPERSIONS) * 2 * 2
    req = ProfileRequest(players=players)
    bridge.check("ProfileRequest", json.loads(bridge.to_json(req)))


def test_the_seeds_are_deterministic() -> None:
    a = gen.simulate_cell(NS, "B2", "de1.5", players=5, games=40)
    b = gen.simulate_cell(NS, "B2", "de1.5", players=5, games=40)
    c = gen.simulate_cell(NS + "-other", "B2", "de1.5", players=5, games=40)
    assert all(np.array_equal(a[k], b[k]) for k in a)
    assert any(not np.array_equal(a[k], c[k]) for k in a)
    fa = [f.model_dump_json() for _, f in gen.clean_players(NS, 2, (30,))]
    fb = [f.model_dump_json() for _, f in gen.clean_players(NS, 2, (30,))]
    assert fa == fb


def test_a_key_draws_from_its_own_stream() -> None:
    """A key's draws depend on its own seed name only, so the set of keys never moves them."""
    data = gen.simulate_cell(NS, "B1", "none", players=3, games=30)
    spec = gen.live_keys()["W9a"]
    rng = np.random.default_rng(gen.seed(NS, gen.cell_seed_name("B1", 1.0, "none", "W9a")))
    g = gen.exp0002()
    c = g.chances(rng, spec.chances, 90).reshape(3, 30)
    e = g.events(rng, c.ravel(), spec.rate["B1"], spec.per_game, "none").reshape(3, 30)
    assert np.array_equal(data["W9a"], np.stack([c, e]))


def test_the_design_names_every_source() -> None:
    d = gen.design()
    assert set(d["live"]) == set(gen.LIVE) and set(d["dead"]) == set(gen.DEAD)
    assert all(v["source"] for v in d["live"].values())
    assert Path(gen.REFERENCE_FILE).is_file()
