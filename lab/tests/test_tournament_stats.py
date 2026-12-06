"""The tournament's statistics (ADR 0120, section 2): Holm's step-down, Benjamini-Hochberg's
step-up, the paired bootstrap's p-value and the Pareto front, each against cases worked by hand."""

from __future__ import annotations

import pytest

from rematch_lab import stats

# ---- Holm --------------------------------------------------------------------------------------


def test_holm_steps_down_and_stops_at_the_first_failure() -> None:
    # Sorted: 0.005 <= 0.05/4, 0.01 <= 0.05/3, then 0.03 > 0.05/2 stops; 0.04 is never reached.
    assert stats.holm([0.01, 0.04, 0.03, 0.005], alpha=0.05) == [True, False, False, True]


def test_holm_rejects_both_of_a_tie_that_passes_and_neither_of_one_that_fails() -> None:
    assert stats.holm([0.02, 0.02], alpha=0.05) == [True, True]  # 0.025, then 0.05
    assert stats.holm([0.03, 0.03], alpha=0.05) == [False, False]  # 0.03 > 0.025 stops


def test_holm_counts_every_candidate_ever_listed() -> None:
    # Two tested, four ever listed: 0.01 <= 0.05/4, then 0.02 > 0.05/3.
    assert stats.holm([0.01, 0.02], alpha=0.05, m=4) == [True, False]
    assert stats.holm([0.01, 0.02], alpha=0.05) == [True, True]


def test_holm_of_nothing_is_nothing_and_m_cannot_undercount() -> None:
    assert stats.holm([], alpha=0.05) == []
    with pytest.raises(ValueError):
        stats.holm([0.01, 0.02], alpha=0.05, m=1)


# ---- Benjamini-Hochberg ------------------------------------------------------------------------


def test_bh_takes_the_largest_rank_under_its_line() -> None:
    # Lines 0.0125, 0.025, 0.0375, 0.05: the first three pass, 0.2 does not.
    assert stats.bh([0.01, 0.02, 0.03, 0.2], q=0.05) == [True, True, True, False]
    # m = 3: 0.012 <= 0.0167; 0.04 > 0.0333; 0.6 > 0.05.
    assert stats.bh([0.04, 0.012, 0.6], q=0.05) == [False, True, False]


def test_bh_steps_up_past_a_rank_that_fails() -> None:
    # 0.03 > 0.025, but 0.035 <= 0.05 at rank 2 rejects both; Holm rejects neither.
    assert stats.bh([0.03, 0.035], q=0.05) == [True, True]
    assert stats.holm([0.03, 0.035], alpha=0.05) == [False, False]


def test_bh_ties_and_padding() -> None:
    assert stats.bh([0.04, 0.04], q=0.05) == [True, True]  # rank 2's line is 0.05
    # m = 4: lines 0.0125 and 0.025; 0.04 is past both.
    assert stats.bh([0.04, 0.04], q=0.05, m=4) == [False, False]
    assert stats.bh([], q=0.1) == []
    with pytest.raises(ValueError):
        stats.bh([0.01], q=0.05, m=0)


# ---- the paired bootstrap ----------------------------------------------------------------------


def test_bootstrap_p_of_no_difference_is_one() -> None:
    assert stats.paired_bootstrap_p([1, 0, 1], [1, 0, 1], seed=7, n=999) == 1.0


def test_bootstrap_p_of_a_constant_difference_is_its_floor() -> None:
    # Every centred resample has mean 0, never as far as the observed 1: p = 1 / (n + 1).
    assert stats.paired_bootstrap_p([1, 1, 1], [0, 0, 0], seed=7, n=999) == pytest.approx(0.001)


def test_bootstrap_p_of_two_units_is_a_half() -> None:
    # d = [2, 0], centred [1, -1]: a resample's mean is +-1 with probability 1/2, 0 otherwise.
    p = stats.paired_bootstrap_p([2, 0], [0, 0], seed=11, n=20000)
    assert 0.49 < p < 0.51


def test_bootstrap_p_is_fixed_by_its_seed() -> None:
    a = [0.3, 0.1, 0.9, 0.4, 0.5, 0.2, 0.8]
    b = [0.2, 0.2, 0.5, 0.4, 0.1, 0.3, 0.6]
    once = stats.paired_bootstrap_p(a, b, seed=3, n=2000)
    assert once == stats.paired_bootstrap_p(a, b, seed=3, n=2000)
    assert 0 < once < 1


def test_bootstrap_p_refuses_empty_or_unpaired_input() -> None:
    with pytest.raises(ValueError):
        stats.paired_bootstrap_p([], [], seed=1, n=100)
    with pytest.raises(ValueError):
        stats.paired_bootstrap_p([1, 2], [1], seed=1, n=100)
    with pytest.raises(ValueError):
        stats.paired_bootstrap_p([1], [0], seed=1, n=0)


# ---- the Pareto front --------------------------------------------------------------------------


def test_pareto_front_drops_the_dominated_and_keeps_ties() -> None:
    rows = [{"a": 1, "b": 1}, {"a": 2, "b": 0}, {"a": 0, "b": 0}, {"a": 1, "b": 1}]
    # (0, 0) is dominated by (1, 1); the two (1, 1) rows dominate neither each other nor (2, 0).
    assert stats.pareto_front(rows, {"a": "max", "b": "max"}) == [0, 1, 3]


def test_pareto_front_reads_each_sense() -> None:
    rows = [{"recall": 0.8, "clean": 0.10}, {"recall": 0.7, "clean": 0.05},
            {"recall": 0.7, "clean": 0.12}]
    # The third is worse than the first on both: lower recall, more clean players flagged.
    assert stats.pareto_front(rows, {"recall": "max", "clean": "min"}) == [0, 1]


def test_pareto_front_of_nothing_and_bad_senses() -> None:
    assert stats.pareto_front([], {"a": "max"}) == []
    with pytest.raises(ValueError):
        stats.pareto_front([{"a": 1}], {"a": "up"})
    with pytest.raises(ValueError):
        stats.pareto_front([{"a": 1}], {})


def test_non_finite_values_are_refused() -> None:
    nan, inf = float("nan"), float("inf")
    with pytest.raises(ValueError):
        stats.paired_bootstrap_p([nan, 1], [0, 0], seed=1, n=100)
    with pytest.raises(ValueError):
        stats.paired_bootstrap_p([1, 1], [inf, 0], seed=1, n=100)
    with pytest.raises(ValueError):
        stats.pareto_front([{"a": 1}, {"a": nan}], {"a": "max"})
