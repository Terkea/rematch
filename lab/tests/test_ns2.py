"""T2's NS-2 scorer (rematch_lab.ns2, lab/benchmarks/ns2/DESIGN.md) on a tiny hand-made fixture:
the chance baseline, a planted-signal player scoring 1, ties, the general focus, the leakage
checks, the controls, and the tournament's KPI hook."""

from __future__ import annotations

import copy

import pytest

from rematch_lab import ns2, tournament

KEYS = list(ns2.EVAL_ONLY_KEYS)
T = "2026-03-01T00:00:00Z"


def unit(uid: str, band: str, pre_epl: dict[str, float], post_epl: dict[str, float]) -> dict:
    return {
        "id": uid,
        "pre": {
            "games": 31,
            "last_played_at": "2026-02-28T23:00:00Z",
            "epl": pre_epl,
            "player": {"id": uid, "now": T, "band": band, "games_in_window": 31},
        },
        "post": {"games": 40, "first_played_at": "2026-03-01T00:05:00Z", "epl": post_epl},
    }


def fixture() -> dict:
    """Four players. `planted` loses most to W9a before and after t; `tie2` has W5 and W6 tied
    for second; `tie1` has three keys tied first; `one` has a single source."""
    return {
        "schema": ns2.FACTS_SCHEMA,
        "keys": KEYS,
        "t": T,
        "units": [
            unit("planted", "B1", {"W9a": 3.0, "W4.missed": 1.0},
                 {"W9a": 4.0, "W4.missed": 1.0, "W5": 0.5}),
            unit("tie2", "B1", {"W5": 2.0, "W4.missed": 1.0},
                 {"W4.missed": 3.0, "W5": 1.0, "W6": 1.0, "W9b": 0.2}),
            unit("tie1", "B2", {"W6": 1.0},
                 {"W4.allowed": 2.0, "W6": 2.0, "W7.traps": 2.0, "W5": 0.1}),
            unit("one", "B2", {"W7.prep": 1.0}, {"W7.prep": 0.7}),
        ],
    }


def ranking(uid: str, focus: tuple[str, str | None] | None, *, conf: float = 0.9) -> dict:
    if focus is None:
        return {"id": uid, "ranked": [], "focuses": ["general"]}
    wid, variant = focus
    return {
        "id": uid,
        "ranked": [
            {"id": "W1", "variant": None, "rank": 1, "confidence": 0.5, "state": "active"},
            {"id": wid, "variant": variant, "rank": 2, "confidence": conf, "state": "active"},
        ],
        "focuses": [wid],
    }


# ---- one player ---------------------------------------------------------------------------------


def test_top_credit_plain_and_zero() -> None:
    epl = {"W4.missed": 3.0, "W5": 2.0, "W6": 1.0, "W9a": 0.0}
    assert ns2.top_credit(epl, "W4.missed") == 1.0
    assert ns2.top_credit(epl, "W5") == 1.0
    assert ns2.top_credit(epl, "W6") == 0.0
    assert ns2.top_credit(epl, "W9a") == 0.0  # no points lost: never a source
    assert ns2.top_credit(epl, "W7.prep") == 0.0  # absent: no points lost


def test_ties_share_the_slots_left() -> None:
    tie2 = fixture()["units"][1]["post"]["epl"]
    assert ns2.top_credit(tie2, "W4.missed") == 1.0
    assert ns2.top_credit(tie2, "W5") == 0.5
    assert ns2.top_credit(tie2, "W6") == 0.5
    tie1 = fixture()["units"][2]["post"]["epl"]
    for k in ("W4.allowed", "W6", "W7.traps"):
        assert ns2.top_credit(tie1, k) == pytest.approx(2 / 3)
    assert ns2.top_credit(tie1, "W5") == 0.0
    # The credits always sum to the slots the sources fill.
    for epl in (tie2, tie1):
        assert sum(ns2.top_credit(epl, k) for k in KEYS) == pytest.approx(2.0)


def test_fewer_sources_than_slots() -> None:
    one = fixture()["units"][3]["post"]["epl"]
    assert ns2.top_credit(one, "W7.prep") == 1.0
    assert sum(ns2.top_credit(one, k) for k in KEYS) == 1.0


def test_bad_points_lost_refused() -> None:
    with pytest.raises(ValueError):
        ns2.top_credit({"W5": float("nan")}, "W5")
    with pytest.raises(ValueError):
        ns2.top_credit({"W5": -1.0}, "W5")


def test_chance_is_slots_over_keys() -> None:
    f = fixture()
    assert ns2.chance_values(f) == pytest.approx([2 / 8, 2 / 8, 2 / 8, 1 / 8])
    # Over the 17 keys, with at least two sources, 2 / 17.
    assert ns2.chance(f["units"][0]["post"]["epl"], ns2.RANKABLE_KEYS) == pytest.approx(2 / 17)


def test_a_tied_ranker_scores_its_mean_credit() -> None:
    epl = fixture()["units"][1]["post"]["epl"]
    assert ns2.credit_of(epl, ["W4.missed", "W6"]) == pytest.approx(0.75)
    assert ns2.credit_of(epl, []) == 0.0
    assert ns2.argmax_keys({"W5": 1.0, "W6": 1.0, "W9a": 0.5}, KEYS) == ["W5", "W6"]
    assert ns2.argmax_keys({"W5": 0.0}, KEYS) == []


# ---- the focus ----------------------------------------------------------------------------------


def test_focus_key_reads_the_variant() -> None:
    assert ns2.focus_key(ranking("a", ("W4", "missed"))) == "W4.missed"
    assert ns2.focus_key(ranking("a", ("W9a", None))) == "W9a"
    assert ns2.focus_key(ranking("a", None)) is None


def test_focus_key_refuses_a_mismatch() -> None:
    p = ranking("a", ("W4", "missed"))
    p["focuses"] = ["W5"]
    with pytest.raises(ValueError):
        ns2.focus_key(p)


# ---- the facts and the leakage checks -----------------------------------------------------------


def test_fixture_is_clean_and_profile_sees_only_the_past() -> None:
    f = fixture()
    assert ns2.check_facts(f) == []
    players = ns2.profile_players(f)
    assert [p["id"] for p in players] == ["planted", "tie2", "tie1", "one"]
    assert all("epl" not in p and "post" not in p for p in players)


@pytest.mark.parametrize(
    ("path", "value", "says"),
    [
        (("pre", "last_played_at"), "2026-03-01T00:00:00Z", "before t is not before t"),
        (("post", "first_played_at"), "2026-02-28T00:00:00Z", "next game is before t"),
        (("post", "games"), 39, "not 40"),
        (("pre", "games"), 29, "fewer than 30"),
        (("pre", "player", "now"), "2026-03-02T00:00:00Z", "now is after t"),
        (("post", "epl"), {"W1": 1.0}, "outside the facts' keys"),
        (("post", "epl"), {"W5": 0.0}, "no points lost"),
    ],
)
def test_leaky_or_short_facts_are_refused(path: tuple[str, ...], value: object, says: str) -> None:
    f = fixture()
    node = f["units"][0]
    for p in path[:-1]:
        node = node[p]
    node[path[-1]] = value
    problems = ns2.check_facts(f)
    assert any(says in p for p in problems), problems
    with pytest.raises(ValueError):
        ns2.profile_players(f)


# ---- the KPI ------------------------------------------------------------------------------------


def test_kpi_planted_ties_general_and_order() -> None:
    f = fixture()
    ranked = {"players": [
        ranking("one", None),
        ranking("tie1", ("W6", None)),
        ranking("tie2", ("W5", None)),
        ranking("planted", ("W9a", None)),
    ]}
    units = ["planted", "tie2", "tie1", "one"]
    assert ns2.kpi(f, ranked, units) == pytest.approx([1.0, 0.5, 2 / 3, 0.0])
    assert ns2.coverage_kpi(f, ranked, units) == [1.0, 1.0, 1.0, 0.0]


def test_a_planted_signal_scores_one_for_every_unit() -> None:
    planted, keys = ns2.plant(fixture(), "T2/test")
    assert ns2.check_facts(planted) == []
    ranked = {"players": [
        ranking(uid, tuple(k.split(".")) if "." in k else (k, None)) for uid, k in keys.items()
    ]}
    assert ns2.kpi(planted, ranked, list(keys)) == [1.0] * 4
    assert ns2.own_past_values(planted) == [1.0] * 4


# ---- baselines, controls and summaries ----------------------------------------------------------


def test_peer_and_own_past_baselines() -> None:
    f = fixture()
    band = {"B1": {"W4.missed": 0.1, "W5": 0.05}, "B2": {"W6": 0.1, "W7.traps": 0.1}}
    # B1 -> W4.missed; B2 -> W6 and W7.traps tied.
    assert ns2.peer_values(f, band) == pytest.approx([1.0, 1.0, 2 / 3, 0.0])
    # Own past: planted W9a; tie2 W5; tie1 W6; one W7.prep.
    assert ns2.own_past_values(f) == pytest.approx([1.0, 0.5, 2 / 3, 1.0])


def test_shuffle_is_a_derangement_within_band_and_deterministic() -> None:
    f = fixture()
    m = ns2.shuffle(f, "T2/test")
    assert m == ns2.shuffle(f, "T2/test")
    band = {u["id"]: u["pre"]["player"]["band"] for u in f["units"]}
    assert all(band[a] == band[b] and a != b for a, b in m.items())


def test_select_depends_on_the_namespace_only() -> None:
    ids = [f"p{i}" for i in range(50)]
    a = ns2.select(ids, "T2/dev", 10)
    assert a == ns2.select(list(reversed(ids)), "T2/dev", 10)
    assert a != ns2.select(ids, "sealed:T2", 10)


def test_controls_pass_on_a_persistent_cohort_and_fail_when_shuffled_is_as_good() -> None:
    # 40 players, each losing most to its own key before and after t: P1 and P2 pass.
    units = []
    for i in range(40):
        k = KEYS[i % len(KEYS)]
        other = KEYS[(i + 3) % len(KEYS)]
        units.append(unit(f"u{i:02d}", "B1", {k: 2.0, other: 1.0},
                          {k: 3.0, other: 0.5, KEYS[(i + 5) % len(KEYS)]: 0.4}))
    f = {"schema": ns2.FACTS_SCHEMA, "keys": KEYS, "t": T, "units": units}
    c = ns2.controls(f, "T2/test")
    assert c["p1_planted"]["pass"] and c["p2_own_past_minus_shuffled"]["pass"] and c["pass"]
    # Every player's past says the same key, so the shuffled past is as good: P2 fails.
    same = copy.deepcopy(f)
    for u in same["units"]:
        u["pre"]["epl"] = {"W5": 1.0}
        u["post"]["epl"] = {"W5": 1.0, "W6": 0.5, "W9a": 0.4}
    c = ns2.controls(same, "T2/test")
    assert not c["p2_own_past_minus_shuffled"]["pass"] and not c["pass"]


def test_summary_and_paired() -> None:
    s = ns2.summary([1.0, 0.0, 1.0, 0.0])
    assert s["value"] == 0.5 and s["lo"] < 0.5 < s["hi"] and s["n"] == 4
    d = ns2.paired([1.0, 1.0, 0.0, 1.0], [0.0, 1.0, 0.0, 0.0])
    assert d["value"] == pytest.approx(0.5)
    with pytest.raises(ValueError):
        ns2.paired([1.0], [1.0, 0.0])


# ---- the tournament's hook ----------------------------------------------------------------------


def test_the_harness_lists_ns2_as_a_max_kpi() -> None:
    assert tournament.KPI_HOOKS["ns2"][0] == "max"
    plan = {"kpis": [{"name": "ns2", "sense": "min"}]}
    assert tournament.hook_problems(plan) == [
        "the KPI ns2 is the harness's, and its sense is max"
    ]
    assert tournament.hook_problems({"kpis": [{"name": "ns2", "sense": "max"}]}) == []


def test_the_harness_computes_a_hooked_kpi_the_score_left_out() -> None:
    f = fixture()
    ranked = {"players": [ranking(u["id"], ("W9a", None)) for u in f["units"]]}
    plan = {"kpis": [{"name": "shown", "sense": "max"}, {"name": "ns2", "sense": "max"},
                     {"name": "ns2_coverage", "sense": "max"}]}
    scored = {"units": ["one", "planted"], "kpis": {"shown": [0.0, 1.0]}}
    kpis = tournament.hooked_kpis(plan, scored, f, ranked)
    assert kpis["ns2"] == [0.0, 1.0]  # in the score's unit order
    assert kpis["ns2_coverage"] == [1.0, 1.0]
    with pytest.raises(SystemExit):
        tournament.hooked_kpis({"kpis": [{"name": "nope", "sense": "max"}]}, scored, f, ranked)
