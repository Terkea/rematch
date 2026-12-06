//! Priority scoring (R2 Task 12, TS M2 Task 16, ADR-R2-5).
//!
//! `estimate_weakness` turns a weakness series into a shrunk posterior against the band
//! reference and scores it:
//! - only points at most [`WINDOW_DAYS`] old count, recency-weighted with a 60-day half-life,
//!   counted by the pipeline's [`PriorRule`] (production: their effective sample size divided by
//!   their game-to-game dispersion, EXP-0006 and ADR 0110);
//! - the prior is `{pooled_rate, N0[key]}`, capped by the rule at two of the player's own games,
//!   or `Beta(1, 1)` without a benchmark;
//! - `confidence = P(theta > band median)`;
//! - `excess = max(0, mean - median) * (n_unweighted / games) * epl_per_event`;
//! - `priority = excess * trainability * confidence * (1 - fatigue)`, 0 unless the reason is
//!   `Ok` (benchmark present, at least [`MIN_GAMES`] games and at least one in-window event)
//!   and the estimate is `credible` (ADR 0101). The champion's flag: its 80% interval lies above
//!   the median and its excess is at least [`RANK_MIN_EXCESS_PER_GAME`]. Below that floor the
//!   excess and the confidence are still reported, but nothing is ranked: "not enough evidence
//!   yet";
//! - `credible` and `priority` are set by [`flag_family`], the flagging seam (ADR 0120), once a
//!   profile's keys are all estimated, so a [`FlagRule`] may decide across the keys together
//!   (Holm, Benjamini-Hochberg). The `_unflagged_by` functions leave them unset (`false`, 0);
//!   every other estimating function flags its one estimate as a family of one, which for the
//!   champion's per-key rule is the whole decision;
//! - W5 has no peer row by design (the opponents' W5 in games against the player is the
//!   player's own W6 mirrored, ADR 0081), so [`model_baseline`] gives it the evaluation's own
//!   prediction as its benchmark, and since `rank-v2` (EXP-0040) its prior, by the same rule
//!   as a peer row ([`estimate_weakness_against_model`]);
//! - with no in-window event, confidence is 0 and the percentile is `None`: we never express
//!   certainty about a weakness that was never observed;
//! - invalid points are skipped and counted, so no NaN or infinity reaches the output.
//!
//! Every stage comes from a [`PipelineSpec`] (ADR 0120), and the rules above are the champion's
//! (its [`FlagRule`] is the 80% interval and the floor). The `_by` functions take a spec,
//! [`estimate_weakness`] and [`estimate_weakness_against_model`] run the champion, and the `_with`
//! functions the champion with another prior rule.

use serde::{Deserialize, Serialize};

use crate::constants::{RANKABLE, min_evidence, n0, trainability};
use crate::pipeline::{ExcessRule, FlagRule, PipelineSpec};
use crate::stats::posterior::{BetaPosterior, lower_bound, posterior, prob_above};
use crate::stats::quantiles::{QuartileRef, percentile_from_quartiles};
use crate::stats::variant::{MAX_DISPERSION, PriorRule};
use crate::stats::weights::{HALF_LIFE_DAYS, recency_weight, weighted_counts};
use crate::types::{Band, BandReferenceStat, MetricId, WeaknessKey};
use crate::weakness::observe_game::T_WIN;

/// The name of the ranking rule (ADR 0101's floor: [`RANK_MIN_EXCESS_PER_GAME`], the credible
/// 80% interval, [`MIN_GAMES`], `MODEL_LOSS_PER_WINNING_EPISODE`). A change to the rule is a
/// new name and a new algorithm version (ADR 0104, `algorithm/CHANGELOG.md`). `rank-v2`
/// (EXP-0040, algo-8.0.0): W5 takes the champion's prior against its evaluation baseline,
/// instead of the flat `Beta(1, 1)` of `rank-v1`.
pub const RANKING_VERSION: &str = "rank-v2";
/// Points older than this many days are outside the 6-month window (inclusive bound).
pub const WINDOW_DAYS: f64 = 183.0;
/// Fewer analysed games in the window than this gives `InsufficientData` (section 6.3).
pub const MIN_GAMES: u32 = 30;
/// An estimate is precise when its 80% interval is at most this fraction of the band median.
pub const PRECISE_REL_WIDTH: f64 = 0.25;
/// Largest plausible events or opportunities of one point; larger values are invalid (they keep
/// every sum finite).
pub const MAX_POINT_COUNT: f64 = 1e9;
/// Largest usable band EPL per event (expected points lost, in pawns' worth of win share per
/// event; real values are below 1). Larger values mean a broken reference: no benchmark.
pub const MAX_EPL_PER_EVENT: f64 = 1e3;
/// A weakness ranks only when it costs at least this many points per game beyond the benchmark
/// (ADR 0101): one game's result every 50 games, about 14 Elo by the research's upper-bound
/// conversion (0.03 points per game is about 20 Elo, improvement-engine section 5).
pub const RANK_MIN_EXCESS_PER_GAME: f64 = 0.02;
/// Score the evaluation expects a winning episode to lose: the episode starts at
/// `W >= T_WIN` (85), and the win percentage is the expected score (ADR 0101).
pub const MODEL_LOSS_PER_WINNING_EPISODE: f64 = (100.0 - T_WIN) / 100.0;

/// Why an estimate can or cannot be ranked (TS `reason`).
#[derive(Clone, Copy, Debug, PartialEq, Eq, Hash, Serialize, Deserialize)]
#[serde(rename_all = "snake_case")]
pub enum EstimateReason {
    Ok,
    NoBenchmark,
    InsufficientData,
    /// Benchmark and games are sufficient, but no event in the window: nothing is claimed.
    NoEvents,
}

/// A scored weakness (TS `WeaknessEstimate`, plus the unweighted event count for the contract).
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(rename_all = "camelCase")]
pub struct WeaknessEstimate {
    pub key: WeaknessKey,
    /// Recency-weighted events and opportunities inside the window.
    pub k: f64,
    pub n: f64,
    /// Raw opportunities and events inside the window (contract `opportunities`/`events`).
    pub n_unweighted: f64,
    pub k_unweighted: f64,
    pub posterior: BetaPosterior,
    pub band_median: Option<f64>,
    pub band_p40: Option<f64>,
    /// Band percentile of the posterior mean (lower rate is better), `None` without benchmark.
    pub percentile: Option<f64>,
    pub confidence: f64,
    pub excess: f64,
    pub trainability: f64,
    pub priority: f64,
    /// The plan fatigue the priority is scaled by (clamped to `[0, 1]`), kept so the flagging
    /// pass can price a flagged estimate. Serialised only when it is not 0 (always, until plans
    /// exist), so the stored and the lab's shapes are unchanged.
    #[serde(default, skip_serializing_if = "is_zero")]
    pub fatigue: f64,
    pub precise: bool,
    pub min_evidence_met: bool,
    pub reason: EstimateReason,
    /// The evidence clears the spec's flagging rule ([`flag_family`]; the champion's, ADR 0101:
    /// the 80% interval lies above the median and the excess is at least
    /// [`RANK_MIN_EXCESS_PER_GAME`]).
    #[serde(default)]
    pub credible: bool,
    /// The benchmark is [`model_baseline`] (the evaluation's prediction), not a peer or band row.
    #[serde(default)]
    pub model_baseline: bool,
    /// Points skipped as invalid (see [`estimate_weakness`]).
    pub invalid_points: u32,
}

/// The benchmark of a key that has no peer comparison by design (ADR 0101): for W5, the failure
/// rate at which a player loses exactly [`MODEL_LOSS_PER_WINNING_EPISODE`] per winning episode,
/// `0.15 / e`, where `e` is the player's own score lost per failure (`1 - score`, so 0.5 for a
/// draw and 1 for a loss; `None` or invalid counts as 1). Its quartiles are that one rate, and
/// its EPL per event is `e`, so the excess is the score lost per game beyond the evaluation's
/// prediction. `None` for every other key.
pub fn model_baseline(key: WeaknessKey, epl_per_event: Option<f64>) -> Option<BandReferenceStat> {
    if key != WeaknessKey::W5 {
        return None;
    }
    let e = epl_per_event
        .filter(|e| e.is_finite() && *e > 0.0)
        .map_or(1.0, |e| e.min(1.0));
    let rate = (MODEL_LOSS_PER_WINNING_EPISODE / e).min(1.0);
    Some(BandReferenceStat {
        metric: MetricId::Weakness(key),
        median: rate,
        p25: rate,
        p40: rate,
        p75: rate,
        pooled_rate: Some(rate),
        epl_per_event: Some(e),
        opps_per_game: None,
        opp_slope_per_100: None,
        n_players: 0,
        n_games: 0,
        low_sample: false,
    })
}

/// Input of [`estimate_weakness`]. `points` are `(events, opportunities, epl, age_days)`; `epl`
/// is carried for TS parity and not used (excess uses the band EPL per event).
#[derive(Clone, Copy, Debug)]
pub struct EstimateInput<'a> {
    pub key: WeaknessKey,
    pub points: &'a [(f64, f64, f64, f64)],
    pub games_in_window: u32,
    pub band: Band,
    pub reference: Option<&'a BandReferenceStat>,
    /// Plan fatigue in `[0, 1]`; 0 until plans exist (M6/M7). Clamped, NaN counts as 0.
    pub fatigue: f64,
}

/// The band prior of a reference: `pooled_rate` in `[0, 1]`, `epl_per_event` in
/// `[0, MAX_EPL_PER_EVENT]`, finite quartiles and a median in `[0, 1]`; otherwise there is no benchmark.
fn benchmark(r: Option<&BandReferenceStat>) -> Option<(&BandReferenceStat, f64, f64)> {
    let r = r?;
    let pooled = r.pooled_rate.filter(|p| (0.0..=1.0).contains(p))?;
    let epl = r
        .epl_per_event
        .filter(|e| (0.0..=MAX_EPL_PER_EVENT).contains(e))?;
    let finite = [r.p25, r.p40, r.median, r.p75]
        .iter()
        .all(|x| x.is_finite());
    (finite && (0.0..=1.0).contains(&r.median)).then_some((r, pooled, epl))
}

/// A usable point: finite, non-negative events, opportunities and EPL with
/// `events <= opportunities <= MAX_POINT_COUNT`, events either 0 or at least 1 (real counts
/// are integers, so a fraction below 1 is corrupt), and a finite age. A negative finite age is
/// clock skew and valid (it weighs 1, ADR-R2-5 section 5).
fn valid_point(&(e, o, epl, age): &(f64, f64, f64, f64)) -> bool {
    let ok = |x: f64| x.is_finite() && x >= 0.0;
    ok(e)
        && (e == 0.0 || e >= 1.0)
        && ok(o)
        && ok(epl)
        && age.is_finite()
        && e <= o
        && o <= MAX_POINT_COUNT
}

/// Estimate and score one weakness (TS `estimateWeakness`).
///
/// Reasons: fewer than [`MIN_GAMES`] games is `InsufficientData` (it wins over a missing
/// benchmark, because it is what the player can fix); otherwise no usable reference is
/// `NoBenchmark`; otherwise no in-window event is `NoEvents`. All three force priority 0.
/// Without a benchmark the posterior uses `Beta(1, 1)`, `band_*` and `percentile` are `None`,
/// and confidence and excess are 0. Whenever `k_unweighted == 0` (whatever the reason),
/// confidence is 0 and `percentile` is `None`.
///
/// Invalid points (see `valid_point`: non-finite or negative values, events above
/// opportunities, implausibly large counts, a non-finite age) are skipped and counted in
/// `invalid_points`. Valid points older than [`WINDOW_DAYS`] are ignored, not invalid.
///
/// This is the champion's estimate ([`PipelineSpec::champion`]); [`estimate_weakness_by`] runs
/// any spec.
pub fn estimate_weakness(i: &EstimateInput) -> WeaknessEstimate {
    estimate_weakness_by(i, &PipelineSpec::champion())
}

/// [`estimate_weakness`] under the champion with another prior rule.
pub fn estimate_weakness_with(i: &EstimateInput, rule: PriorRule) -> WeaknessEstimate {
    estimate_weakness_by(i, &with_prior(rule))
}

/// [`estimate_weakness`] under `spec`'s stages, flagged as a family of one ([`flag_family`]).
pub fn estimate_weakness_by(i: &EstimateInput, spec: &PipelineSpec) -> WeaknessEstimate {
    flagged_alone(estimate_weakness_unflagged_by(i, spec), spec)
}

/// [`estimate_weakness_by`] before the flagging pass: `credible` is false and the priority 0
/// until [`flag_family`] runs on the profile's estimates.
pub fn estimate_weakness_unflagged_by(i: &EstimateInput, spec: &PipelineSpec) -> WeaknessEstimate {
    estimate_with_prior(i, None, spec)
}

fn flagged_alone(mut e: WeaknessEstimate, spec: &PipelineSpec) -> WeaknessEstimate {
    flag_family(std::slice::from_mut(&mut e), &spec.flag);
    e
}

fn is_zero(x: &f64) -> bool {
    *x == 0.0
}

fn with_prior(rule: PriorRule) -> PipelineSpec {
    PipelineSpec {
        prior: rule,
        ..PipelineSpec::champion()
    }
}

/// [`estimate_weakness`] against a [`model_baseline`] row (ADR 0101): the row sets the
/// comparison (median, excess, the ranking floor), and since `rank-v2` (EXP-0040, ADR 0101
/// Amendment 1) also the prior, by the same rule as a peer row: `{rate, min(N0, 2 n / games)}`.
/// The estimate is marked `model_baseline`.
/// The champion's; [`estimate_weakness_against_model_by`] runs any spec.
pub fn estimate_weakness_against_model(i: &EstimateInput) -> WeaknessEstimate {
    estimate_weakness_against_model_by(i, &PipelineSpec::champion())
}

/// [`estimate_weakness_against_model`] under the champion with another prior rule.
pub fn estimate_weakness_against_model_with(
    i: &EstimateInput,
    rule: PriorRule,
) -> WeaknessEstimate {
    estimate_weakness_against_model_by(i, &with_prior(rule))
}

/// [`estimate_weakness_against_model`] under `spec`'s stages, flagged as a family of one.
pub fn estimate_weakness_against_model_by(
    i: &EstimateInput,
    spec: &PipelineSpec,
) -> WeaknessEstimate {
    flagged_alone(estimate_weakness_against_model_unflagged_by(i, spec), spec)
}

/// [`estimate_weakness_against_model_by`] before the flagging pass ([`flag_family`]).
pub fn estimate_weakness_against_model_unflagged_by(
    i: &EstimateInput,
    spec: &PipelineSpec,
) -> WeaknessEstimate {
    WeaknessEstimate {
        model_baseline: true,
        ..estimate_with_prior(i, None, spec)
    }
}

/// The data's `(k, n)` under `rule`: the recency-weighted sums, or with `effective_counts` the
/// weighted rate over the effective number of chances (Kish), `n_eff = (sum w n)^2 / sum w^2 n`,
/// divided with `dispersion` by the Pearson dispersion of the per-game counts.
fn data_counts(points: &[(f64, f64, f64)], rule: PriorRule) -> (f64, f64) {
    let (k, n) = weighted_counts(points, HALF_LIFE_DAYS);
    if !rule.effective_counts || n <= 0.0 {
        return (k, n);
    }
    let s2: f64 = points
        .iter()
        .filter(|p| !p.2.is_nan())
        .map(|&(_, o, age)| recency_weight(age, HALF_LIFE_DAYS).powi(2) * o)
        .sum();
    if s2 <= 0.0 {
        return (k, n);
    }
    let rate = (k / n).clamp(0.0, 1.0);
    let mut n_eff = n * n / s2;
    if rule.dispersion {
        n_eff /= dispersion(points, rate);
    }
    (rate * n_eff, n_eff)
}

/// The Pearson dispersion `sum (k - n p)^2 / (n p (1 - p)) / (G - 1)` over the `G` games with a
/// chance, clamped to `[1, MAX_DISPERSION]`; 1 with fewer than two such games or a rate of 0 or 1.
fn dispersion(points: &[(f64, f64, f64)], rate: f64) -> f64 {
    let var = rate * (1.0 - rate);
    let games: Vec<_> = points
        .iter()
        .filter(|&&(_, o, age)| o > 0.0 && !age.is_nan())
        .collect();
    if games.len() < 2 || var <= 0.0 {
        return 1.0;
    }
    let chi2: f64 = games
        .iter()
        .map(|&&(e, o, _)| (e - o * rate).powi(2) / (o * var))
        .sum();
    let phi = chi2 / (games.len() - 1) as f64;
    if phi.is_finite() {
        phi.clamp(1.0, MAX_DISPERSION)
    } else {
        1.0
    }
}

/// The band prior's strength under `rule`: `n0[key]`, capped at `prior_games` of the player's
/// own games counted as the data are (`n / games_in_window` chances a game).
fn prior_strength(key: WeaknessKey, n: f64, games_in_window: u32, rule: PriorRule) -> f64 {
    match rule.prior_games {
        Some(g) if games_in_window > 0 => n0(key).min(g * n / f64::from(games_in_window)),
        _ => n0(key),
    }
}

/// `prior` overrides the benchmark's `{pooled_rate, n0[key]}` prior as `(mu, n0)`.
fn estimate_with_prior(
    i: &EstimateInput,
    prior: Option<(f64, f64)>,
    spec: &PipelineSpec,
) -> WeaknessEstimate {
    let rule = spec.prior;
    // The champion's excess is the only rule so far (ADR 0120): a second rule makes this a match.
    let ExcessRule::PerTypeEpl = spec.excess;
    let valid: Vec<_> = i.points.iter().filter(|p| valid_point(p)).collect();
    let invalid_points = u32::try_from(i.points.len() - valid.len()).unwrap_or(u32::MAX);
    let in_window: Vec<_> = valid
        .into_iter()
        .filter(|p| p.3 <= WINDOW_DAYS)
        .copied()
        .collect();
    let weighted: Vec<_> = in_window.iter().map(|&(e, o, _, a)| (e, o, a)).collect();
    let (k, n) = data_counts(&weighted, rule);
    let (k_unweighted, n_unweighted) = in_window
        .iter()
        .fold((0.0, 0.0), |(ks, ns), &(e, o, _, _)| (ks + e, ns + o));

    let bench = benchmark(i.reference);
    let post = match (prior, bench) {
        (Some((mu, strength)), _) => posterior(k, n, mu, strength),
        (None, Some((_, pooled, _))) => posterior(
            k,
            n,
            pooled,
            prior_strength(i.key, n, i.games_in_window, rule),
        ),
        (None, None) => posterior(k, n, 0.5, 2.0),
    };
    let train = trainability(i.key, i.band);
    let fatigue = if i.fatigue.is_nan() {
        0.0
    } else {
        i.fatigue.clamp(0.0, 1.0)
    };

    let (band_median, band_p40, percentile, confidence, excess, precise) = match bench {
        Some((r, _, epl)) => {
            let q = QuartileRef {
                p25: r.p25,
                p40: r.p40,
                median: r.median,
                p75: r.p75,
            };
            let pct = percentile_from_quartiles(post.mean, &q, false);
            let per_game = if i.games_in_window == 0 {
                0.0
            } else {
                n_unweighted / f64::from(i.games_in_window)
            };
            // Bounded factors: rate gap <= 1, per_game <= points * MAX_POINT_COUNT,
            // epl <= MAX_EPL_PER_EVENT, so the product is finite; the guard is defensive.
            let excess = (post.mean - r.median).max(0.0) * per_game * epl;
            let excess = if excess.is_finite() { excess } else { 0.0 };
            let width = post.interval.high - post.interval.low;
            (
                Some(r.median),
                Some(r.p40),
                pct.is_finite().then_some(pct),
                prob_above(&post, r.median),
                excess,
                width <= PRECISE_REL_WIDTH * r.median,
            )
        }
        None => (None, None, None, 0.0, 0.0, false),
    };

    let no_events = k_unweighted == 0.0;
    let (confidence, percentile) = if no_events {
        (0.0, None)
    } else {
        (confidence, percentile)
    };

    let reason = if i.games_in_window < MIN_GAMES {
        EstimateReason::InsufficientData
    } else if bench.is_none() {
        EstimateReason::NoBenchmark
    } else if no_events {
        EstimateReason::NoEvents
    } else {
        EstimateReason::Ok
    };

    WeaknessEstimate {
        key: i.key,
        k,
        n,
        n_unweighted,
        k_unweighted,
        posterior: post,
        band_median,
        band_p40,
        percentile,
        confidence,
        excess,
        trainability: train,
        priority: 0.0,
        fatigue,
        precise,
        min_evidence_met: n_unweighted >= min_evidence(i.key),
        reason,
        credible: false,
        model_baseline: false,
        invalid_points,
    }
}

/// The flagging pass (ADR 0120): sets `credible` and `priority` on a profile's estimates under
/// `rule`. An estimate is credible when its reason is `Ok`, the rule selects it, and its excess
/// is at least the rule's `min_excess`; its priority is then
/// `excess * trainability * confidence * (1 - fatigue)`, and 0 otherwise.
///
/// - `PerKey { level }` selects each estimate on its own: its `level` lower bound lies above the
///   benchmark's median (the decision of algo-8.0.0, exactly).
/// - `Holm { alpha }` and `Bh { q }` decide over the family: the estimates whose key is
///   [`RANKABLE`], each with `p = 1 - confidence` (`p = 1` unless `Ok`), so `m` is the number of
///   rankable estimates given (17 for a profile, 1 for a lone estimate). Holm sorts the p-values
///   ascending and selects while `p_(i) <= alpha / (m - i + 1)`; BH selects the `k` smallest for
///   the largest `k` with `p_(k) <= k q / m`. Ties sort by position, so the result does not
///   depend on the sort. Other keys are not selected. The floor applies after the selection, so
///   it never changes `m`.
pub fn flag_family(estimates: &mut [WeaknessEstimate], rule: &FlagRule) {
    let selected: Vec<bool> = match *rule {
        FlagRule::PerKey { level, .. } => estimates
            .iter()
            .map(|e| {
                e.band_median
                    .is_some_and(|m| lower_bound(&e.posterior, level) > m)
            })
            .collect(),
        FlagRule::Holm { alpha, .. } => select_by_rank(estimates, |rank, m, p| {
            p <= alpha / (m - rank + 1) as f64
        }, false),
        FlagRule::Bh { q, .. } => {
            select_by_rank(estimates, |rank, m, p| p <= rank as f64 * q / m as f64, true)
        }
    };
    let min_excess = rule.min_excess();
    for (e, sel) in estimates.iter_mut().zip(selected) {
        e.credible = e.reason == EstimateReason::Ok && sel && e.excess >= min_excess;
        e.priority = if e.credible {
            e.excess * e.trainability * e.confidence * (1.0 - e.fatigue)
        } else {
            0.0
        };
    }
}

/// The family's p-value surrogate of an estimate: the posterior chance its rate is at or below
/// the median, `1 - confidence`; 1 unless `Ok` (nothing was tested).
fn p_surrogate(e: &WeaknessEstimate) -> f64 {
    if e.reason == EstimateReason::Ok && e.confidence.is_finite() {
        (1.0 - e.confidence).clamp(0.0, 1.0)
    } else {
        1.0
    }
}

/// A multiple-testing procedure over the rankable estimates: `passes(rank, m, p)` at the 1-based
/// `rank` of the sorted p-values. Step-down (Holm, `step_up` false) selects up to the first rank
/// that fails; step-up (BH) up to the last rank that passes.
fn select_by_rank(
    estimates: &[WeaknessEstimate],
    passes: impl Fn(usize, usize, f64) -> bool,
    step_up: bool,
) -> Vec<bool> {
    let mut family: Vec<(f64, usize)> = estimates
        .iter()
        .enumerate()
        .filter(|(_, e)| RANKABLE.contains(&e.key))
        .map(|(i, e)| (p_surrogate(e), i))
        .collect();
    family.sort_by(|a, b| a.0.total_cmp(&b.0).then(a.1.cmp(&b.1)));
    let m = family.len();
    let mut ranks = family
        .iter()
        .enumerate()
        .map(|(r, &(p, _))| passes(r + 1, m, p));
    let keep = if step_up {
        family.len() - ranks.rev().position(|ok| ok).unwrap_or(family.len())
    } else {
        ranks.position(|ok| !ok).unwrap_or(family.len())
    };
    let mut selected = vec![false; estimates.len()];
    for &(_, i) in &family[..keep] {
        selected[i] = true;
    }
    selected
}

/// Rankable estimates (every key but W9d and W12) by priority descending, then by key string
/// (TS `rankWeaknesses`). Non-finite priorities (only possible in hand-built estimates) sort
/// after every finite one, by key.
pub fn rank_weaknesses(v: Vec<WeaknessEstimate>) -> Vec<WeaknessEstimate> {
    let mut v: Vec<_> = v
        .into_iter()
        .filter(|e| RANKABLE.contains(&e.key))
        .collect();
    v.sort_by(|a, b| {
        let (fa, fb) = (a.priority.is_finite(), b.priority.is_finite());
        fb.cmp(&fa)
            .then_with(|| {
                if fa && fb {
                    b.priority.total_cmp(&a.priority)
                } else {
                    std::cmp::Ordering::Equal
                }
            })
            .then_with(|| a.key.as_str().cmp(b.key.as_str()))
    });
    v
}
