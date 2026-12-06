"""EXP-0040's math_check (math.md, ADR 0118): every result of math.md, sections 1 to 4.

The diagnosis (Result 1) is checked in exact arithmetic (the evidence gate's binomial, the
smallest excess of a W5 estimate whose interval clears the baseline, by enumeration) and on the
model of W5's estimate, which is itself checked against a per-player transcription of
`priority.rs` and `posterior.rs`. The emulation (Result 2) is checked against the lines of the
product it reads, and `analysis.Identity` against posteriors built by hand that it must accept and
reject. The planning figures (Result 3) are re-simulated from this script's own seed and compared
with the committed power.json; the rule's criterion, size and error (Results 4 to 6) in exact
binomial arithmetic and by simulation of `decide`. Nothing here calls the algorithm: no check
prints a share or a recall of the run. Randomness only from
`seed("EXP-0040", "math_check/simulation")`.

Each check prints `PASS  <name>` or `FAIL  <name>: <detail>`; the script exits 1 if any fails.
"""

from __future__ import annotations

import json
import math
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import sympy as sp
from scipy import stats

from rematch_lab.experiments import DEFAULT_CAP, seed
from rematch_lab.stats import newcombe_paired

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
import analysis  # noqa: E402
import power  # noqa: E402

EXP = "EXP-0040"
N = analysis.CLEAN_PER_CELL * 6
M = analysis.GUARD_PER_CELL * 6
BAR = 0.02
ALPHA = 0.05
MARGIN = 0.10
MEDIAN = 0.15
CHANCE = 0.4
MIN_EVIDENCE_W5 = 15
FLOOR = 0.02
POWER_JSON = json.loads((HERE / "power.json").read_text(encoding="utf-8"))
RNG = np.random.default_rng(seed(EXP, "math_check/simulation"))
FAILURES: list[str] = []


def check(name: str, ok: bool, detail: str = "") -> None:
    if "|" in name:  # a fixed name, then the figures it found (mutants match the name)
        name, found = name.split("|", 1)
        detail = found + (f"; {detail}" if detail else "")
    print(f"{'PASS' if ok else 'FAIL'}  {name}{': ' + detail if detail else ''}")
    if not ok:
        FAILURES.append(name)


def source(rel: str) -> str:
    return (REPO / rel).read_text(encoding="utf-8")


def body_of(text: str, start: str, end: str) -> str:
    """The text from `start` to `end`, comments removed."""
    part = text[text.index(start) :]
    part = part[: part.index(end)]
    return "\n".join(line.split("//")[0] for line in part.splitlines())


def hold_cut(n: int) -> int:
    """x*: the largest count with B(x; n, 0.02) <= alpha / 2 (Result 4)."""
    xs = np.arange(int(3 * BAR * n) + 1)
    return int(xs[stats.binom.cdf(xs, n, BAR) <= ALPHA / 2].max())


def flat_shapes(k: float, n: float) -> tuple[float, float]:
    """Today's W5 posterior: the flat Beta(1, 1), i.e. (mu, n0) = (0.5, 2), updated."""
    return 2 * 0.5 + k, 2 * (1 - 0.5) + n - k


def one_estimate(c: np.ndarray, e: np.ndarray, prior: str) -> tuple[bool, float]:
    """One player's W5 flag and excess, transcribed line by line from `estimate_with_prior`,
    `data_counts`, `dispersion`, `prior_strength` and `posterior` (no vectors)."""
    g = len(c)
    k_w = n_w = s2 = 0.0
    for t in range(g):
        w = 0.5 ** (((g - 1 - t) * 0.5 + 1 / 24) / 60.0)
        k_w += w * e[t]
        n_w += w * c[t]
        s2 += w * w * c[t]
    k, n = k_w, n_w
    if n > 0 and s2 > 0:
        rate = min(max(k_w / n_w, 0.0), 1.0)
        n_eff = n_w * n_w / s2
        var = rate * (1 - rate)
        played = [t for t in range(g) if c[t] > 0]
        if len(played) >= 2 and var > 0:
            chi2 = sum((e[t] - c[t] * rate) ** 2 / (c[t] * var) for t in played)
            phi = min(max(chi2 / (len(played) - 1), 1.0), 10.0)
        else:
            phi = 1.0
        n_eff /= phi
        k, n = rate * n_eff, n_eff
    if prior == "flat":
        a, b = flat_shapes(k, n)
    else:
        s = min(30.0, 2.0 * n / g)
        a, b = s * MEDIAN + k, s * (1 - MEDIAN) + n - k
    a, b = (a if a > 0 else 1e-3), (b if b > 0 else 1e-3)
    mean = a / (a + b)
    low = min(stats.beta.ppf(0.1, a, b), mean)
    n_raw, k_raw = float(sum(c)), float(sum(e))
    excess = max(0.0, mean - MEDIAN) * n_raw / g * 1.0
    flag = k_raw > 0 and low > MEDIAN and excess >= FLOOR and n_raw >= MIN_EVIDENCE_W5
    return flag, excess


# ---- R0: the design and the lines of the product the proofs read -------------------------------


def r0_design() -> None:
    check(
        "R0 the arms: 12,288 clean players at 30 and 60 games; 3,840 W5-flawed at 30 and 80",
        (N, analysis.CLEAN_GAMES, M, analysis.GUARD_GAMES, analysis.GUARD_DECIDING)
        == (12288, (30, 60), 3840, (30, 80), 80),
    )
    check(
        "R0 the bar 0.02, the interval 95% two-sided, the margin 0.10, the guard's level 0.90",
        (analysis.BAR, analysis.LEVEL, analysis.MARGIN, analysis.GUARD_LEVEL)
        == (BAR, 1 - ALPHA, MARGIN, 0.90),
    )
    check(
        "R0 the budget is 64,512 profile and rank calls, cap 150%",
        analysis.BUDGET == {"profile_calls": 64512, "rank_calls": 64512} and DEFAULT_CAP == 1.5,
    )
    gen = analysis.load_generator(analysis.SEED_NS)
    w5 = gen.KEYS["W5"]
    row = gen.stat("W5", w5["mu_b2"], peer=False)
    check(
        "R0 the generator's W5: one chance a game with probability 0.4, the baseline 0.15 with an "
        "epl of 1.0 in every band, no peer row",
        w5["chances"] == ("bernoulli", CHANCE)
        and not w5["peer"]
        and (row.median, row.pooled_rate, row.p25, row.p75, row.epl_per_event)
        == (MEDIAN, MEDIAN, MEDIAN, MEDIAN, 1.0)
        and all(gen.peer_rate("W5", b) == MEDIAN for b in gen.BANDS),
    )
    names = analysis.seed_names(gen)
    check(
        "R0 the registered namespace is EXP-0040; a feasibility run's is under scratch/; 12 names",
        analysis.SEED_NS == "EXP-0040"
        and analysis.SCRATCH_NS == "EXP-0040/scratch"
        and len(set(names)) == 12
        and not any(n.startswith(("power/", "math_check/")) for n in names),
    )
    pri = source("backend/crates/profile-core/src/stats/priority.rs")
    # Since algo-8.0.1 (ADR 0120) the estimate reads its floor, interval and prior rule from a
    # pipeline spec passed in, and the champion's spec is these constants. A line the proof reads
    # is there as the run had it, or in its spec form with the champion's values.
    spec_src = REPO / "backend/crates/profile-core/src/pipeline.rs"
    spec_text = source(str(spec_src.relative_to(REPO))) if spec_src.exists() else ""
    champion_spec = (
        "level: INTERVAL_LEVEL," in spec_text
        and "min_excess: RANK_MIN_EXCESS_PER_GAME," in spec_text
        and "prior: PriorRule::CHAMPION," in spec_text
        and "pub const CHAMPION_FLAG: FlagRule = FlagRule::PerKey {" in spec_text
        and "FlagRule::PerKey { level, .. } => estimates" in pri
        and "let min_excess = rule.min_excess();" in pri
    )
    spec_lines = source("backend/crates/profile-core/src/stats/posterior.rs") + spec_text + pri
    spec_form = {
        "let credible = reason == EstimateReason::Ok && above && excess >= RANK_MIN_EXCESS_PER_GAME;": [
            "e.credible = e.reason == EstimateReason::Ok && sel && e.excess >= min_excess;"
        ],
        "post.interval.low > r.median,": [
            ".is_some_and(|m| lower_bound(&e.posterior, level) > m)",
            "    if level == INTERVAL_LEVEL {\n        return p.interval.low;\n    }",
        ],
        "estimate_with_prior(i, None, variant::current())": [
            "estimate_weakness_by(i, &PipelineSpec::champion())",
            "estimate_with_prior(i, None, spec)",
        ],
        "estimate_weakness_against_model_with(i, variant::current())": [
            "estimate_weakness_against_model_by(i, &PipelineSpec::champion())"
        ],
        "..estimate_with_prior(i, None, rule)": ["..estimate_with_prior(i, None, spec)"],
        "excess * train * confidence * (1.0 - fatigue)": [
            "e.excess * e.trainability * e.confidence * (1.0 - e.fatigue)"
        ],
    }

    def has(line: str) -> bool:
        return line in pri or (
            champion_spec and line in spec_form and all(x in spec_lines for x in spec_form[line])
        )

    lines = [
        "..estimate_with_prior(i, Some((0.5, 2.0)), variant::current())",
        "estimate_with_prior(i, None, variant::current())",
        "(Some((mu, strength)), _) => posterior(k, n, mu, strength),",
        "(None, Some((_, pooled, _))) => posterior(",
        "prior_strength(i.key, n, i.games_in_window, rule),",
        "Some(g) if games_in_window > 0 => n0(key).min(g * n / f64::from(games_in_window)),",
        "let excess = (post.mean - r.median).max(0.0) * per_game * epl;",
        "post.interval.low > r.median,",
        "let credible = reason == EstimateReason::Ok && above && excess >= RANK_MIN_EXCESS_PER_GAME;",
        "pub const RANK_MIN_EXCESS_PER_GAME: f64 = 0.02;",
        "min_evidence_met: n_unweighted >= min_evidence(i.key),",
        "pub const MODEL_LOSS_PER_WINNING_EPISODE: f64 = (100.0 - T_WIN) / 100.0;",
    ]
    # Since algo-8.0.0 (rank-v2) the product is the shipped candidate: W5's override is gone,
    # `estimate_weakness_against_model` takes the rule's prior like `estimate_weakness`. Results 1
    # and 2 read the run's product, so either the run's line or the shipped pair must be there.
    shipped = [
        '"rank-v2"',
        "estimate_weakness_against_model_with(i, variant::current())",
        "..estimate_with_prior(i, None, rule)",
    ]
    if lines[0] not in pri and all(has(x) for x in shipped):
        lines = lines[1:]
    missing = [x for x in lines if not has(x)]
    check("R0 priority.rs has the lines Results 1 and 2 read", not missing, f"{missing}")
    post = source("backend/crates/profile-core/src/stats/posterior.rs")
    check(
        "R0 posterior.rs: alpha = n0 mu + k, beta = n0 (1 - mu) + (n - k), the 10% quantile",
        "let alpha = floor_zero(n0 * mu + k);" in post
        and "let beta = floor_zero(n0 * (1.0 - mu) + (n - k));" in post
        and "let low = dist.quantile(tail).unwrap_or(mean).min(mean);" in post,
    )
    consts = source("backend/crates/profile-core/src/constants.rs")
    variant = source("backend/crates/profile-core/src/stats/variant.rs")
    check(
        "R0 n0(W5) = 30, min_evidence(W5) = 15, and the champion's prior is worth two games",
        "W5 | W6 => 30.0," in consts
        and "W5 | W6 => 15.0," in consts
        and "pub const CHAMPION: PriorRule = PriorRule::CHALLENGER;" in variant
        and re.search(r"CHALLENGER: PriorRule = PriorRule \{\s*prior_games: Some\(2\.0\),", variant)
        is not None
        and (analysis.N0_W5, analysis.PRIOR_GAMES, analysis.FLAT) == (30.0, 2.0, (0.5, 2.0)),
    )
    est = source("backend/crates/profile/src/estimates.rs")
    check(
        "R0 compute_estimates: a key with a benchmark row uses it and the band prior; only a key "
        "without one uses its evaluation baseline and the flat prior",
        "let peer = reference.and_then(|r| r.get(&MetricId::Weakness(key)));" in est
        and re.search(r"let modelled = peer\s*\.is_none\(\)", est) is not None
        and "reference: peer.or(modelled)," in est
        and re.search(
            r"if modelled\.is_some\(\) \{\s*estimate_weakness_against_model(_by|_unflagged_by)?"
            r"\(&input(, spec)?\)\s*\} else \{\s*estimate_weakness(_by|_unflagged_by)?\(&input(, spec)?\)",
            est,
        )
        is not None
        # Since the flagging seam (ADR 0120) the estimates are flagged together, by the spec's rule.
        and ("_unflagged_by" not in est or "flag_family(&mut estimates, &spec.flag);" in est),
    )
    lab_rs = source("backend/crates/bench/src/lab.rs")
    mapping = source("backend/crates/profile/src/coaching/mapping.rs")
    ranking = [
        body_of(lab_rs, "pub fn rank_player(", "let drills"),
        body_of(mapping, "pub fn claimable_weakness(", "fn count("),
        body_of(mapping, "pub fn ranked_weakness(", "\n}\n"),
        body_of(pri, "pub fn rank_weaknesses(", "\n}\n"),
    ]
    if "pub fn flag_family(" in pri:  # the flagging seam (ADR 0120) is part of the ranking
        ranking.append(body_of(pri, "pub fn flag_family(", "\n}\n"))
    check(
        "R0 the ranking never reads model_baseline (rank_player, claimable_weakness, "
        "ranked_weakness, rank_weaknesses)",
        all("model_baseline" not in b for b in ranking) and all(len(b) > 100 for b in ranking),
    )
    check(
        "R0 profile_player passes the facts' reference and model_reference to compute_estimates",
        "f.reference.as_ref(),\n        &f.model_reference," in lab_rs,
    )


# ---- R1: why W5 flags clean players ------------------------------------------------------------


def r1_diagnosis() -> None:
    ev30 = float(stats.binom.sf(MIN_EVIDENCE_W5 - 1, 30, CHANCE))
    ev60 = float(stats.binom.sf(MIN_EVIDENCE_W5 - 1, 60, CHANCE))
    check(
        f"R1 the evidence gate: P(Bin(30, 0.4) >= 15)|{ev30:.4f} at 30 games, {ev60:.4f} at 60",
        abs(ev30 - 0.1754) < 5e-5 and abs(ev60 - 0.9950) < 5e-5,
    )
    best = None
    for g in (30, 60, 80):
        low = None
        for n in range(MIN_EVIDENCE_W5, g + 1):
            for k in range(1, n + 1):
                a, b = flat_shapes(k, n)
                if stats.beta.ppf(0.1, a, b) > MEDIAN:
                    ex = (a / (a + b) - MEDIAN) * n / g
                    if low is None or ex < low[0]:
                        low = (ex, k, n)
                    break
        if g == 30:
            best = low
    assert best is not None
    k, n = sp.Integer(best[1]), sp.Integer(best[2])
    exact = (sp.Rational(1) + k) / (n + 2) - sp.Rational(3, 20)
    exact = exact * n / 30
    check(
        f"R1 at 30 games the smallest excess of a W5 estimate whose interval clears 0.15|"
        f"{best[0]:.4f} at k = {best[1]}, n = {best[2]} (exactly {exact})",
        (best[1], best[2]) == (4, 16) and exact == sp.Rational(92, 1350) and best[0] > 0.06,
    )
    kk, nn = sp.symbols("k n", positive=True)
    pull = sp.simplify((kk + 1) / (nn + 2) - kk / nn)
    check(
        "R1 the flat prior pulls the mean towards 1/2: (k + 1)/(n + 2) - k/n = (n - 2k)/(n (n + 2))",
        sp.simplify(pull - (nn - 2 * kk) / (nn * (nn + 2))) == 0,
    )
    m = POWER_JSON["model"]
    c30, c60 = m["clean"]["30"], m["clean"]["60"]
    check(
        f"R1 on the model, 30 games|evidence {c30['evidence']}, interval above 0.15 given evidence "
        f"{c30['above_given_evidence']}, smallest flagged excess {c30['min_excess_flagged']}, "
        f"floors of 0.06 and 0.07 {c30['share']['floor 0.06']} and {c30['share']['floor 0.07']} "
        f"against {c30['share']['flat']}",
        abs(c30["evidence"] - ev30) < 0.003
        and c30["above_given_evidence"] > 0.12
        and c30["min_excess_flagged"] > 0.06
        and c30["share"]["floor 0.06"] == c30["share"]["flat"],
    )
    check(
        f"R1 on the model, 60 games: the gate opens and the share follows the interval|evidence "
        f"{c60['evidence']}, above given evidence {c60['above_given_evidence']}, share "
        f"{c60['share']['flat']}",
        c60["evidence"] > 0.99 and abs(c60["share"]["flat"] - c60["above_given_evidence"]) < 0.01,
    )


def r1_model() -> None:
    """The vectorised model in power.py against the per-player transcription, on random players
    at the clean rate and at the guard's, under both priors."""
    bad = 0
    total = 0
    for theta in (MEDIAN, 0.30, 0.45):
        for g in (30, 60, 80):
            c, e = power.draw(RNG, 300, g, theta)
            for prior in ("flat", "candidate"):
                got = power.w5_flags(c, e, prior)
                for i in range(len(c)):
                    flag, excess = one_estimate(c[i], e[i], prior)
                    total += 1
                    if flag != bool(got["flag"][i]) or abs(excess - got["excess"][i]) > 1e-12:
                        bad += 1
    check(
        f"R1 the model equals a per-player transcription of priority.rs|{total} estimates, "
        f"{bad} different",
        bad == 0,
    )


# ---- R2: the emulation is exact ----------------------------------------------------------------


def fake(key: str, k: float, n: float, a: float, b: float, base: bool, **kw) -> SimpleNamespace:
    est = {
        "key": key,
        "k": k,
        "n": n,
        "n_unweighted": n,
        "k_unweighted": k,
        "band_median": MEDIAN,
        "band_p40": MEDIAN,
        "trainability": 0.9,
        "min_evidence_met": True,
        "reason": "ok",
        "invalid_points": 0,
        "model_baseline": base,
        "posterior": SimpleNamespace(alpha=a, beta=b),
    }
    est.update(kw)
    return SimpleNamespace(**est)


class Prof(SimpleNamespace):
    def model_dump(self, exclude: set[str]) -> dict:
        return {k: v for k, v in vars(self).items() if k not in exclude}


def r2_identity() -> None:
    k, n, g = 3.7, 11.2, 30
    s = min(30.0, 2.0 * n / g)
    other = SimpleNamespace(key="W1", value=1)

    def pair(cand_a: float, cand_b: float, cand_base: bool = False) -> tuple[Prof, Prof]:
        ref = Prof(id="p", games_in_window=g, estimates=[other, fake("W5", k, n, *flat_shapes(k, n), True)])
        cand = Prof(
            id="p",
            games_in_window=g,
            estimates=[other, fake("W5", k, n, cand_a, cand_b, cand_base)],
        )
        return ref, cand

    def accepts(ref: Prof, cand: Prof) -> bool:
        try:
            analysis.Identity(MEDIAN).player(ref, cand)
        except SystemExit:
            return False
        return True

    right = pair(s * MEDIAN + k, s * (1 - MEDIAN) + n - k)
    wrong_prior = pair(*flat_shapes(k, n))
    uncapped = pair(30 * MEDIAN + k, 30 * (1 - MEDIAN) + n - k)
    marked = pair(s * MEDIAN + k, s * (1 - MEDIAN) + n - k, cand_base=True)
    check(
        "R2 Identity accepts the champion's prior at the baseline and rejects the flat prior, an "
        "uncapped n0 and a candidate still marked model_baseline",
        accepts(*right) and not accepts(*wrong_prior) and not accepts(*uncapped) and not accepts(*marked),
    )
    gen = analysis.load_generator(analysis.SCRATCH_NS)
    data = {
        key: np.stack([np.ones((1, 40), dtype=np.int64), np.zeros((1, 40), dtype=np.int64)])
        for key in gen.KEYS
    }
    f = gen.facts("B2", "x", data, 0, 30, analysis.SCHEDULE, analysis.RHO)
    cf = analysis.candidate(f)
    added = set(cf.reference) - set(f.reference)
    check(
        "R2 the candidate's facts add W5's own baseline row as its benchmark row and change nothing "
        "else",
        added == {"weakness:W5"}
        and cf.reference["weakness:W5"] == f.model_reference["W5"]
        and all(cf.reference[x] == f.reference[x] for x in f.reference)
        and cf.model_dump(exclude={"reference"}) == f.model_dump(exclude={"reference"}),
    )
    a, b = sp.symbols("a b", positive=True)
    kk, nn, ss, mu = sp.symbols("k n s mu", positive=True)
    shapes = {a: ss * mu + kk, b: ss * (1 - mu) + nn - kk}
    check(
        "R2 the candidate's posterior mean is (k + 0.15 s)/(n + s), shrunk to the baseline",
        sp.simplify((a / (a + b)).subs(shapes) - (kk + ss * mu) / (nn + ss)) == 0,
    )


# ---- R3: the planning figures ------------------------------------------------------------------


def r3_model() -> None:
    m = POWER_JSON["model"]
    players = 40_000
    agree = True
    rows = []
    for arm, theta in (("clean", MEDIAN), ("guard", 0.30)):
        c, e = power.draw(RNG, players, 80, theta)
        for g in (30, 60, 80):
            for prior in ("flat", "candidate"):
                p = float(power.w5_flags(c[:, :g], e[:, :g], prior)["flag"].mean())
                want = m[arm][str(g)]["share"][prior]
                se = math.sqrt(max(want * (1 - want), 1e-6) / players + want * (1 - want) / m["players"])
                ok = abs(p - want) <= 4 * se + 1e-4
                agree &= ok
                rows.append(f"{arm}@{g} {prior} {p:.4f}/{want}")
    check(f"R3 the model's shares, re-simulated, within 4 standard errors of power.json|{'; '.join(rows)}", agree)
    c30 = m["clean"]["30"]["share"]
    g80 = m["guard"]["80"]
    cal = POWER_JSON["calibration"]
    ratio = 52 / 1536 / c30["flat"]
    check(
        f"R3 the planning share|today {c30['flat']}, candidate {c30['candidate']}, ratio "
        f"{ratio:.4f} (52 of 1,536 in EXP-0039), planning {c30['candidate'] * ratio:.4f}",
        abs(cal["ratio"] - ratio) < 1e-4 and abs(cal["planning_candidate"] - c30["candidate"] * ratio) < 1e-4,
    )
    z = (52 - 1536 * c30["flat"]) / math.sqrt(1536 * c30["flat"] * (1 - c30["flat"]))
    r38 = 16 / 774 / c30["flat"]
    pooled = 68 / 2310 / c30["flat"]
    check(
        f"R3 the calibration's samples|EXP-0039's ratio {ratio:.4f} (z = {z:.2f} against the "
        f"model), EXP-0038's {r38:.4f}, pooled {pooled:.4f}; the planning ratio is the largest",
        abs(cal["exp39_z"] - z) < 1e-3
        and abs(cal["exp38_ratio"] - r38) < 1e-4
        and abs(cal["pooled_ratio"] - pooled) < 1e-4
        and ratio > pooled > r38,
    )
    t = g80["table"]
    check(
        f"R3 the guard on the model, 80 games|recall {g80['share']['flat']} today, "
        f"{g80['share']['candidate']} with the candidate, loss {t[2] - t[1]:.4f}, no gain",
        t[1] == 0.0 and 0.05 < t[2] - t[1] < MARGIN,
    )
    levers = m["clean"]["30"]["share"]
    check(
        f"R3 the levers set aside|clean at 30: floor 0.07 {levers['floor 0.07']}, evidence 20 "
        f"{levers['evidence 20']} (at 60 {m['clean']['60']['share']['evidence 20']}), Jeffreys "
        f"{levers['jeffreys']}, n0 30 uncapped {levers['baseline30']}; guard at 80: floor 0.06 "
        f"{g80['share']['floor 0.06']}, n0 30 {g80['share']['baseline30']}, Jeffreys "
        f"{g80['share']['jeffreys']}",
        g80["share"]["floor 0.06"] < g80["share"]["flat"] - MARGIN
        and g80["share"]["baseline30"] < g80["share"]["flat"] - MARGIN
        and m["clean"]["60"]["share"]["evidence 20"] > 0.10
        and levers["jeffreys"] * ratio > 0.019,
    )


# ---- R4: the primary criterion, its error and its power ----------------------------------------


def r4_primary() -> None:
    cut = hold_cut(N)
    err = float(stats.binom.cdf(cut, N, BAR))
    check(
        f"R4 x* at N = 12,288 and its error|x* = {cut}, B(x*; N, 0.02) = {err:.4f} <= 0.025",
        cut == 215 and err <= ALPHA / 2,
    )
    holds = [analysis.w5_holds(x, N)[0] for x in (cut - 1, cut, cut + 1)]
    check(
        "R4 the rule's Clopper-Pearson criterion holds exactly at counts up to x*",
        holds == [True, True, False],
    )
    cs = POWER_JSON["clean_size"]
    rows = {p: float(stats.binom.cdf(cut, N, p)) for p in (0.012, 0.014, 0.016, 0.018)}
    check(
        "R4 the power at 12,288|"
        + ", ".join(f"{v:.4f} at {p}" for p, v in rows.items()),
        all(abs(rows[p] - cs["power_at"][str(p)]) < 1e-4 for p in rows) and rows[0.016] > 0.9,
    )
    sizes = {int(k): v for k, v in cs["power_by_size"].items()}
    chosen = next(m for m in sorted(sizes) if all(sizes[x] >= 0.90 for x in sizes if x >= m))
    check(
        f"R4 2,048 a cell is the smallest size with power 0.90 at the planning share|"
        f"{chosen} a cell, {sizes[chosen]:.4f}",
        chosen == analysis.CLEAN_PER_CELL == cs["chosen_per_cell"],
    )
    old = float(stats.binom.cdf(hold_cut(1536), 1536, cs["planning_share"]))
    check(
        f"R4 at EXP-0039's 1,536 the same share would be shown with probability|{old:.4f}",
        old < 0.5,
    )


# ---- R5: the guard -----------------------------------------------------------------------------


def r5_guard() -> None:
    gen = analysis.load_generator(analysis.SEED_NS)
    thetas = {b: analysis.guard_theta(gen, b) for b in gen.BANDS}
    excess = {b: (t - MEDIAN) * CHANCE * 1.0 for b, t in thetas.items()}
    check(
        f"R5 the W5 flaw: the same rate and a true excess of 0.06 in every band|{thetas}",
        all(abs(t - 0.30) < 1e-12 for t in thetas.values())
        and all(abs(x - 0.06) < 1e-12 for x in excess.values()),
    )
    src = Path(analysis.__file__).read_text(encoding="utf-8")
    check(
        "R5 simulate_guard draws W5 at the flaw's rate and every other key at the peers'",
        "theta = guard_theta(gen, band) if key == KEY else gen.true_rate(key, band, RHO)" in src,
    )
    bound = float(stats.binom.sf(MIN_EVIDENCE_W5 - 1, 30, CHANCE))
    g30 = POWER_JSON["model"]["guard"]["30"]
    check(
        f"R5 at 30 games no W5 flaw is found more often than the gate allows|recall at most "
        f"{bound:.4f} for any flaw; the model's {g30['share']['flat']}, loss "
        f"{g30['table'][2] - g30['table'][1]:.4f}",
        g30["share"]["flat"] <= bound and g30["table"][2] - g30["table"][1] < MARGIN / 2,
    )
    gs = POWER_JSON["guard_size"]
    rows = {int(k): v for k, v in gs["by_size"].items()}
    chosen = next(
        m for m in sorted(rows) if rows[m]["sizing"] >= 0.90 and max(rows[m]["margin"].values()) <= 0.10
    )
    check(
        f"R5 640 a cell is the smallest guard size that passes the model's table with its loss 0.005 "
        f"larger 0.90 of the time and the margin at most 0.10|{chosen} a cell: "
        f"{rows[chosen]['sizing']} (at the model's loss {rows[chosen]['model']}, 0.01 larger "
        f"{rows[chosen]['plus_0.01']}), margin {max(rows[chosen]['margin'].values())}",
        chosen == analysis.GUARD_PER_CELL == gs["chosen_per_cell"],
    )
    sims = 3000
    tables = RNG.multinomial(M, [0.7, 0.0, MARGIN, 0.2], sims)
    passed = np.mean([analysis.decide(0, N, tuple(int(v) for v in t))["decision"] == "ship" for t in tables])
    check(
        f"R5 a loss of exactly the margin passes at most 0.10 of the time, re-simulated at 3,840|"
        f"{passed:.4f} at recall 0.8",
        passed <= 0.10 and abs(passed - gs["by_size"]["640"]["margin"]["0.8"]) < 4 * math.sqrt(0.0025 / sims) + 0.01,
    )


# ---- R6: the rule, its error and the budget ----------------------------------------------------


def r6_rule() -> None:
    cut = hold_cut(N)
    good, bad = (300, 0, 50, 1186), (300, 0, 250, 986)
    got = [
        analysis.decide(cut + 1, N, good)["decision"],
        analysis.decide(cut, N, good)["decision"],
        analysis.decide(cut, N, bad)["decision"],
        analysis.decide(cut + 1, N, bad)["guard"],
    ]
    check(
        "R6 decide: not shown is 'not enough' and reads no guard; shown and held ships; shown and "
        "failed costs detection",
        got == ["not enough", "ship", "the prior costs detection", None],
    )
    margin = max(POWER_JSON["guard_size"]["by_size"]["640"]["margin"].values())
    total = float(stats.binom.cdf(cut, N, BAR)) + margin
    check(f"R6 the rule's error|at most {total:.4f}", total < 0.10)
    calls = 2048 * 6 * 2 * 2 + 640 * 6 * 2 * 2
    check(f"R6 the budget|{calls} profile calls and as many rank calls", calls == 64512)


def r7_predicted() -> None:
    pr = POWER_JSON["predicted"]
    cut = hold_cut(N)
    plan = POWER_JSON["calibration"]["planning_candidate"]
    miss = 1 - float(stats.binom.cdf(cut, N, plan))
    got = pr["calibrated, guard model"]["not enough"]
    check(
        f"R7 the predicted 'not enough' matches the binomial|{got} simulated, {miss:.4f} exact",
        abs(got - miss) < 4 * math.sqrt(miss * (1 - miss) / 4000),
    )
    ship = [pr[k]["ship"] for k in pr if k != "guard_loss_model"]
    check(
        f"R7 the predicted outcome|ship {min(ship)} to {max(ship)}; guard loss "
        f"{pr['guard_loss_model']}",
        0.5 < min(ship) < max(ship) <= 1.0,
    )


# ---- P: the figures the pre-registration quotes (its freeze claims read these lines) ----------


def p_figures() -> None:
    pri = source("backend/crates/profile-core/src/stats/priority.rs")
    consts = source("backend/crates/profile-core/src/constants.rs")
    limits = source("backend/crates/coaching-input/src/limits.rs")
    t_win = int(re.search(r"pub const T_WIN: \w+ = (\d+)", source(
        "backend/crates/profile-core/src/weakness/observe_game.rs")).group(1))
    ok = (
        "pub const MIN_GAMES: u32 = 30;" in pri
        and "W5 | W6 => 15.0," in consts
        and "W5 | W6 => 30.0," in consts
        and "    weaknesses: 24," in limits
        and t_win == 85
        and (100 - t_win) / 100 == MEDIAN
    )
    check(
        f"P1 the product's constants|MIN_GAMES 30; min_evidence(W5) 15; n0(W5) 30; the prior worth "
        f"2 games; the flat prior (0.5, 2.0), Beta(1, 1), one pseudo-event at 1/2 (50%); the floor "
        f"0.02; T_WIN {t_win}, so the baseline {MEDIAN} ({MEDIAN * 100:.0f}%); an 80% interval; "
        f"24 weaknesses kept",
        ok,
    )
    gen = analysis.load_generator(analysis.SEED_NS)
    check(
        f"P2 the design|checkpoints 30, 60 and 80 games; {analysis.CLEAN_PER_CELL:,} a cell in 6 "
        f"cells, {N:,} clean players; {analysis.GUARD_PER_CELL} a cell, {M:,} guard players; "
        f"{analysis.BUDGET['profile_calls']:,} calls, cap {DEFAULT_CAP * 100:.0f}%; the bar "
        f"{analysis.BAR}; a two-sided {analysis.LEVEL * 100:.0f}% interval; the guard's "
        f"{analysis.GUARD_LEVEL * 100:.0f}% interval and margin {analysis.MARGIN:.2f}, twice it "
        f"{2 * analysis.MARGIN:.2f}, a lower end above -{analysis.MARGIN:.2f}; recall at 2; facts {analysis.CHUNK} players a call; rho "
        f"{analysis.RHO:.0f}; a design effect of {gen.DESIGN_EFFECT}; the smoke run 2 players a cell; "
        f"the shapes' tolerance {analysis.PRIOR_TOL:.0e}",
        (analysis.CHUNK, analysis.RHO, gen.DESIGN_EFFECT, DEFAULT_CAP, analysis.PRIOR_TOL)
        == (100, 1.0, 1.5, 1.5, 1e-12),
    )
    theta = analysis.guard_theta(gen, "B2")
    check(
        f"P3 the generator's W5|a chance a game with probability {CHANCE}: about "
        f"{CHANCE * 30:.0f} chances at 30 games, {CHANCE * 60:.0f} at 60; e = 1, an epl of 1.0; the "
        f"guard's rate {theta:.2f}, whose excess ({theta:.2f} - {MEDIAN}) x {CHANCE} x 1.0 is "
        f"{(theta - MEDIAN) * CHANCE:.2f}",
        abs(theta - 0.30) < 1e-12,
    )
    r39 = json.loads(source("lab/experiments/EXP-0039/results.json"))
    k30 = r39["per_floor"][0]["clean_by_key"]["30"]
    k60 = r39["per_floor"][0]["clean_by_key"]["60"]
    n39 = r39["per_floor"][0]["clean"]["30"]["players"]
    alone = r39["per_floor"][0]["clean_floored_only"]["30"]
    other = k30["W4.missed"] + k30["W7.traps"]
    r38 = json.loads(source("lab/experiments/EXP-0038/results.json"))["per_floor"][0]
    n38, w38 = r38["clean"]["30"]["players"], r38["clean_by_key"]["W5"]
    run39 = source("lab/experiments/EXP-0039/run.out")
    secs39 = float(re.search(r"^wall_seconds ([0-9.]+)$", run39, re.M).group(1))
    calls39 = r39["compute"]["actual"]["profile_calls"]
    d3 = source("docs/decisions/0119-what-success-means-for-the-engine.md")
    target = float(re.search(r"D3 false weakness on clean players: at most ([0-9.]+)", d3).group(1))
    room = target - other / n39 - BAR
    pooled = (k30["W5"] + w38) / (n39 + n38)
    plan_pooled = POWER_JSON["model"]["clean"]["30"]["share"]["candidate"] * pooled / POWER_JSON[
        "model"]["clean"]["30"]["share"]["flat"]
    check(
        f"P4 EXP-0039's and EXP-0038's records|EXP-0039: W5 {k30['W5']} of {n39:,} at 30 games "
        f"({k30['W5'] / n39:.3f}, {k30['W5'] / n39:.4f}), {k60['W5']} at 60 ({k60['W5'] / n39:.3f}, "
        f"{k60['W5'] / n39:.4f}); W4.missed {k60['W4.missed']}, W1 {k60['W1']}, W9b {k60['W9b']} at "
        f"60; {alone} flagged by W1 or W9b alone ({alone / n39:.2f}); W4.missed and W7.traps {other} "
        f"({other / n39:.3f}); D3 {target}, leaving {room:.3f} beside a W5 share of 0.02; its run "
        f"{secs39:.0f} seconds for {calls39:,} calls; EXP-0038: W5 {w38} of {n38}; pooled "
        f"{k30['W5'] + w38} of {n39 + n38:,}, a planning share of {plan_pooled:.4f}; Result 11's "
        f"share 0.01",
        (k30["W5"], k60["W5"], w38, n38, target) == (52, 222, 16, 774, 0.05),
    )
    feas = (HERE / "feasibility.out").read_text(encoding="utf-8")
    fsecs = float(re.search(r"^seconds ([0-9.]+)$", feas, re.M).group(1))
    fpeak = float(re.search(r"^peak_mb ([0-9.]+)$", feas, re.M).group(1))
    fcalls = json.loads(re.search(r"^compute (.+)$", feas, re.M).group(1))
    check(
        f"P5 the scratch feasibility run|exit 0; {fcalls['actual']['profile_calls']:,} of "
        f"{fcalls['budget']['profile_calls']:,} calls; {fsecs:,} seconds, {fsecs / 60:.1f} minutes, "
        f"{fsecs / 3600:.3f} CPU-hours; peak {fpeak} MB; the kill rule 2 GB or 1 hour",
        "exit 0" in feas
        and fcalls["actual"] == fcalls["budget"] == analysis.BUDGET
        and fpeak < 2048
        and fsecs < 3600,
    )
    pr = POWER_JSON["predicted"]
    ship_m = [pr["model, guard model"]["ship"], pr["calibrated, guard model"]["ship"]]
    ship_w = [pr["model, guard loss+0.01"]["ship"], pr["calibrated, guard loss+0.01"]["ship"]]
    cost_m = [pr["model, guard model"]["the prior costs detection"],
              pr["calibrated, guard model"]["the prior costs detection"]]
    cost_w = [pr["model, guard loss+0.01"]["the prior costs detection"],
              pr["calibrated, guard loss+0.01"]["the prior costs detection"]]
    ne = [v["not enough"] for k, v in pr.items() if k != "guard_loss_model"]
    prim = [float(stats.binom.cdf(hold_cut(N), N, p)) for p in (
        POWER_JSON["calibration"]["planning_candidate"], POWER_JSON["calibration"]["model_candidate"])]
    check(
        f"P6 the predicted outcome, rounded|the primary shown {min(prim):.2f} to {max(prim):.1f}; at "
        f"the model's loss ship {min(ship_m):.2f} to {max(ship_m):.2f}, costs detection about "
        f"{max(cost_m):.2f}; at a loss 0.01 larger ship {min(ship_w):.2f} to {max(ship_w):.2f}, "
        f"costs detection {min(cost_w):.2f} to {max(cost_w):.2f}; not enough {min(ne):.0f} to "
        f"{max(ne):.2f}",
        min(ship_m) < max(ship_m) and min(cost_w) < max(cost_w),
    )
    heads = [int(x) for x in re.findall(r"^\*\*Result (\d+) ", source(
        "lab/experiments/EXP-0040/math.md"), re.M)]
    r39_11 = re.search(r"^\*\*Result (11) \(", source("lab/experiments/EXP-0039/math.md"), re.M)
    r38_5 = re.search(r"^\*\*Result (5) \(", source("lab/experiments/EXP-0038/math.md"), re.M)
    check(
        f"P7 the results math.md proves|{', '.join(map(str, heads))}; EXP-0039's Result "
        f"{r39_11.group(1)}; EXP-0038's Result {r38_5.group(1)}",
        heads[:7] == [1, 2, 3, 4, 5, 6, 7],
    )
    gs = POWER_JSON["guard_size"]["by_size"]
    clean_sizes = [int(k) for k in POWER_JSON["clean_size"]["power_by_size"]]
    extra = {m: (m - analysis.GUARD_PER_CELL) * 6 * 2 * 2 for m in (1024, 1536)}
    check(
        f"P8 the sizes searched|clean: {min(clean_sizes)} to {max(clean_sizes):,} a cell by 256, "
        f"first 1,792 at a power of 0.80; guard: {', '.join(f'{int(k):,}' for k in sorted(gs, key=int))} "
        f"a cell; sized at a loss of {POWER_JSON['model']['guard']['80']['table'][2] + 0.005:.3f}, "
        f"0.005 above the model's; at a loss 0.01 larger, "
        f"{POWER_JSON['model']['guard']['80']['table'][2] + 0.01:.3f}, 1,024 a cell passes "
        f"{gs['1024']['plus_0.01']} and 1,536 {gs['1536']['plus_0.01']}, for {extra[1024]:,} and "
        f"{extra[1536]:,} more builds; reference recalls 0.6, 0.7, 0.8 and 0.9; the powers 0.80 "
        f"and 0.90",
        sorted(clean_sizes) == list(range(256, 3073, 256)) and extra == {1024: 9216, 1536: 21504},
    )
    issues = json.loads(source(".github/settings/roadmap-issues.json"))
    body = next(i["body"] for i in issues if i["title"].startswith("EXP-0040"))
    body = " ".join(body) if isinstance(body, list) else body
    score = re.search(r"impact (\d) × uncertainty (\d) ÷ cost (\d) = (\d+)", body)
    check(
        f"P10 the issue's value score|impact {score.group(1)}, uncertainty {score.group(2)}, cost "
        f"{score.group(3)}, score {score.group(4)}",
        int(score.group(1)) * int(score.group(2)) // int(score.group(3)) == int(score.group(4)),
    )
    c = POWER_JSON["model"]["clean"]
    size_c = [c[g]["share"]["candidate"] / c[g]["evidence"] for g in ("30", "60")]
    size_t = [c[g]["above_given_evidence"] for g in ("30", "60")]
    losses = []
    for theta in (0.20, 0.225, 0.25, 0.275):
        cc, ee = power.draw(RNG, 40_000, 80, theta)
        losses.append(float(power.w5_flags(cc, ee, "flat")["flag"].mean()
                            - power.w5_flags(cc, ee, "candidate")["flag"].mean()))
    check(
        f"P9 test sizes and the smaller flaws|a calibrated test clears it 0.10 of the time; given the "
        f"gate the candidate's interval clears the "
        f"baseline {min(size_c):.2f} of the time, today's {min(size_t):.2f} to {max(size_t):.2f}; "
        f"flaws of 0.02 to 0.05 a game (rates 0.20 to 0.275) lose {min(losses):.2f} to "
        f"{max(losses):.2f} of their 80-game flags; the diagnosis also ran floors of 0.03 to 0.06, "
        f"minimum evidence 20 and 25, and rates 0.20 to 0.40",
        min(losses) > 0.09 and max(losses) < 0.12,
    )


# ---- N: the registered run's numbers (math.md, section 5) --------------------------------------


def cp(x: int, n: int) -> tuple[float, float]:
    """The 95% Clopper-Pearson interval, written out again from the beta quantiles."""
    lo = 0.0 if x == 0 else float(stats.beta.ppf(ALPHA / 2, x, n - x + 1))
    hi = 1.0 if x == n else float(stats.beta.ppf(1 - ALPHA / 2, x + 1, n - x))
    return lo, hi


def numbers() -> None:
    res = json.loads((HERE / "results.json").read_text(encoding="utf-8"))
    c30, c60 = res["clean"]["30"], res["clean"]["60"]
    x = c30["w5"]["candidate"]["flagged"]
    xr = c30["w5"]["reference"]["flagged"]
    lo, hi = cp(x, N)
    rlo, rhi = cp(xr, N)
    t30 = c30["w5_paired"]["table"]
    check(
        f"N1 the primary|candidate {x} of {N:,} ({x / N:.4f}, {x / N:.3f}), 95% interval "
        f"[{lo:.4f}, {hi:.4f}], [{lo:.3f}, {hi:.3f}]; upper end {hi:.5f} at most 0.02 (x* = "
        f"{hold_cut(N)}); today {xr} ({xr / N:.4f}, {xr / N:.3f}) [{rlo:.3f}, {rhi:.3f}]; {t30[2]} "
        f"flags removed, {t30[1]} added; about half ({x / xr:.2f}); one in {N / xr:.0f} today, one in "
        f"{N / x:.0f} with the candidate",
        x <= hold_cut(N) and abs(hi - res["w5_upper"]) < 1e-6 and res["decision"] == "ship",
    )
    g80, g30 = res["guard"]["80"], res["guard"]["30"]
    t = tuple(g80["table"])
    d, glo, ghi = newcombe_paired(*t, 0.90)
    f80 = g80["w5_flagged"]
    fd, flo, fhi = newcombe_paired(*f80["table"], 0.90)
    band = {b: v["reference"] - v["candidate"] for b, v in g80["by_band"].items()}
    check(
        f"N2 the guard at 80 games|table {t[0]:,}, {t[1]}, {t[2]}, {t[3]} of {M:,}; recall "
        f"{g80['reference']:.3f} to {g80['candidate']:.3f}, {g80['reference']:.4f} to "
        f"{g80['candidate']:.4f}; difference {d:.4f}, 90% interval [{glo:.4f}, {ghi:.4f}], "
        f"[{glo:.3f}, {ghi:.3f}]; a loss of {-d:.4f}, at least {-ghi:.3f}; inside the margin by {glo + MARGIN:.3f}; one flawed player in "
        f"{1 / -d:.0f} loses the flag; flags alone {f80['table'][2]} lost, {fd:.4f} "
        f"[{flo:.4f}, {fhi:.4f}]; by band B1 {band['B1']:.3f}, B2 {band['B2']:.3f}, B3 "
        f"{band['B3']:.3f}; the model's loss 0.081",
        glo > -MARGIN and ghi < 0 and t[1] == 0 and abs(d - res["guard_at_80"]["interval"][0]) < 1e-6,
    )
    check(
        f"N3 the 30-game guard, uninformative|recall {g30['reference']:.3f} to "
        f"{g30['candidate']:.3f}, a loss of {-g30['difference']:.3f} [{-g30['newcombe'][1]:.3f}, "
        f"{-g30['newcombe'][0]:.3f}]; below twice the margin, 0.20",
        not g30["informative"] and g30["reference"] < 2 * MARGIN,
    )
    a30, a60 = c30["any"], c60["any"]
    o30 = c30["other_keys"]
    check(
        f"N4 D3, which the run does not meet|any key at 30 games {a30['candidate']['share']:.3f} "
        f"[{a30['candidate']['clopper_pearson'][0]:.3f}, {a30['candidate']['clopper_pearson'][1]:.3f}] "
        f"with the candidate, {a30['reference']['share']:.3f} today; keys other than W5 "
        f"{o30['flagged']:,} ({o30['share']:.3f}); W1 {c30['by_key']['candidate']['W1']}, W9b "
        f"{c30['by_key']['candidate']['W9b']}, W4.missed {c30['by_key']['candidate']['W4.missed']}; "
        f"at 60 games any key {a60['candidate']['share']:.3f} ({a60['reference']['share']:.3f} "
        f"today), W5 {c60['w5']['reference']['share']:.3f} to {c60['w5']['candidate']['share']:.3f} "
        f"({c60['w5']['reference']['flagged']:,} to {c60['w5']['candidate']['flagged']}); target 0.05",
        a30["candidate"]["share"] > 0.05 and o30["share"] > 0.05,
    )
    run = (HERE / "run.out").read_text(encoding="utf-8")
    secs = float(re.search(r"^wall_seconds ([0-9.]+)$", run, re.M).group(1))
    peak = float(re.search(r"^run_peak_mem_mb ([0-9.]+)$", run, re.M).group(1))
    ident = res["identity"]
    check(
        f"N5 the run|{res['compute']['actual']['profile_calls']:,} profile and rank calls of "
        f"{res['compute']['budget']['profile_calls']:,}; {secs} seconds, {secs / 60:.1f} minutes, "
        f"{secs / 3600:.3f} CPU-hours; peak {peak} MB; the identity on {ident['players']:,} players, "
        f"largest relative error {ident['max_relative_shape_error']:.1e}",
        "exit 0" in run and res["compute"]["actual"] == res["compute"]["budget"],
    )
    model = POWER_JSON["model"]["clean"]["30"]["share"]
    check(
        f"N6 the planning model against the run|today's W5 share {xr / N:.4f} against the model's "
        f"{model['flat']} (ratio {xr / N / model['flat']:.2f}), the candidate's {x / N:.4f} against "
        f"{model['candidate']}; the planning share {POWER_JSON['calibration']['planning_candidate']} "
        f"and ratio {POWER_JSON['calibration']['ratio']} rested on EXP-0039's 0.0339",
        abs(xr / N - model["flat"]) < 0.005,
    )
    # Result 8: what D3 needs after the candidate.
    cut = int(np.arange(N + 1)[stats.binom.cdf(np.arange(N + 1), N, 0.05) <= ALPHA / 2].max())
    need = 0.05 - x / N
    check(
        f"R8 what D3 needs next|keys other than W5 flag {o30['share']:.3f}; with W5 at "
        f"{x / N:.4f} they must fall to about {need:.3f}, a cut of {1 - need / o30['share']:.2f}; at "
        f"{N:,} players any-key share is shown at most 0.05 at counts up to {cut}, with probability "
        f"{stats.binom.cdf(cut, N, 0.04):.4f} at 0.04 and {stats.binom.cdf(cut, N, 0.045):.4f} at "
        f"0.045",
        o30["share"] > need,
    )


def main() -> int:
    r0_design()
    r1_diagnosis()
    r1_model()
    r2_identity()
    r3_model()
    r4_primary()
    r5_guard()
    r6_rule()
    r7_predicted()
    p_figures()
    if (HERE / "results.json").exists():
        numbers()
    print(f"{len(FAILURES)} failure(s)")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    raise SystemExit(main())
