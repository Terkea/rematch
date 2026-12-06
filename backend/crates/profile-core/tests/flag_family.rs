//! The flagging seam (ADR 0120, section 1; PR2 of the proving ground): which estimates are
//! `credible`, so ranked, is decided by a [`FlagRule`].
//!
//! - `PerKey` is the champion and reproduces the per-key rule of algo-8.0.0 exactly: a digest of
//!   `credible` and `priority` over 4,000 seeded random 17-key families was computed by the
//!   pre-seam build (commit 6774c682) and is pinned here; on the same families, flagging the
//!   17 keys together gives what flagging each alone gives, and the rule written out.
//! - `Holm` and `Bh` select exactly the keys computed by hand on 17-key families.
//! - The floor `min_excess` applies under every rule, and only `ok` estimates are flagged.

use profile_core::constants::RANKABLE;
use profile_core::pipeline::{FlagRule, PipelineSpec};
use profile_core::stats::priority::{EstimateInput, WeaknessEstimate, estimate_weakness_by};
use profile_core::stats::rng::Rng;
use profile_core::stats::variant::PriorRule;
use profile_core::types::{Band, BandReferenceStat, MetricId, WeaknessKey};

/// Seeded families of the digest.
const FAMILIES: u32 = 4_000;

fn pick<T: Copy>(rng: &mut Rng, xs: &[T]) -> T {
    xs[((rng.next_f64() * xs.len() as f64) as usize).min(xs.len() - 1)]
}

/// One random player's input for `key`: a benchmark most of the time, a true rate at, below or
/// above its median, 1 to 6 games' worth of points, a random fatigue.
pub struct RandomInput {
    pub points: Vec<(f64, f64, f64, f64)>,
    pub reference: Option<BandReferenceStat>,
    pub games: u32,
    pub band: Band,
    pub fatigue: f64,
}

pub fn random_input(rng: &mut Rng, key: WeaknessKey) -> RandomInput {
    let median: f64 = pick(rng, &[0.004, 0.01, 0.02, 0.05, 0.1, 0.2]);
    let lift: f64 = pick(rng, &[0.5, 1.0, 1.2, 1.5, 2.0, 3.0, 5.0]);
    let truth = (median * lift).min(0.95);
    let chances = pick(rng, &[2.0, 5.0, 10.0, 20.0, 40.0]);
    let games = pick(rng, &[10, 29, 30, 40, 60, 120]);
    let n_points = 1 + (rng.next_f64() * 6.0) as usize;
    let points = (0..n_points)
        .map(|_| {
            let o = (chances * f64::from(games) / n_points as f64)
                .round()
                .max(1.0);
            // A rough binomial draw: the expected count plus a uniform wobble, rounded.
            let e = (o * truth * (0.5 + rng.next_f64())).round().min(o);
            let age = rng.next_f64() * 200.0;
            (e, o, 0.0, age)
        })
        .collect();
    let reference = (rng.next_f64() < 0.85).then(|| BandReferenceStat {
        metric: MetricId::Weakness(key),
        median,
        p25: median * 0.7,
        p40: median * 0.9,
        p75: median * 1.4,
        pooled_rate: Some(median * pick(rng, &[0.9, 1.0, 1.1])),
        epl_per_event: Some(pick(rng, &[0.05, 0.1, 0.25, 0.5])),
        opps_per_game: Some(chances),
        opp_slope_per_100: Some(0.0),
        n_players: 500,
        n_games: 20_000,
        low_sample: false,
    });
    RandomInput {
        points,
        reference,
        games,
        band: pick(rng, &Band::ALL),
        fatigue: if rng.next_f64() < 0.5 {
            0.0
        } else {
            rng.next_f64()
        },
    }
}

/// A random spec: a prior rule and a per-key flag at a random level and floor.
pub fn random_per_key_spec(rng: &mut Rng) -> PipelineSpec {
    PipelineSpec {
        name: "random".to_owned(),
        prior: pick(rng, &[PriorRule::CHAMPION, PriorRule::ALGO_1]),
        flag: FlagRule::PerKey {
            level: pick(rng, &[0.5, 0.6, 0.8, 0.9, 0.95, 0.99]),
            min_excess: pick(rng, &[0.0, 0.005, 0.02, 0.05]),
        },
        ..PipelineSpec::champion()
    }
}

/// FNV-1a over the flags of a family.
fn mix(h: &mut u64, bytes: &[u8]) {
    for b in bytes {
        *h ^= u64::from(*b);
        *h = h.wrapping_mul(0x0100_0000_01b3);
    }
}

fn digest_of(estimates: &[WeaknessEstimate], h: &mut u64) {
    for e in estimates {
        mix(h, e.key.as_str().as_bytes());
        mix(h, &[u8::from(e.credible)]);
        mix(h, &e.priority.to_bits().to_le_bytes());
    }
}

/// The families of the digest, each key estimated (and flagged) on its own by `estimate_weakness_by`.
fn per_key_families() -> (u64, usize, usize) {
    let mut h: u64 = 0xcbf2_9ce4_8422_2325;
    let (mut credible, mut total) = (0, 0);
    for seed in 1..=FAMILIES {
        let mut rng = Rng::new(seed);
        let spec = random_per_key_spec(&mut rng);
        let family: Vec<WeaknessEstimate> = RANKABLE
            .iter()
            .map(|&key| {
                let r = random_input(&mut rng, key);
                estimate_weakness_by(
                    &EstimateInput {
                        key,
                        points: &r.points,
                        games_in_window: r.games,
                        band: r.band,
                        reference: r.reference.as_ref(),
                        fatigue: r.fatigue,
                    },
                    &spec,
                )
            })
            .collect();
        credible += family.iter().filter(|e| e.credible).count();
        total += family.len();
        digest_of(&family, &mut h);
    }
    (h, credible, total)
}

/// Computed by the pre-seam build (algo-8.0.1 of commit 6774c682, the per-key rule inline in
/// `estimate_with_prior`).
const PRE_SEAM_DIGEST: u64 = 0x6787_e685_e85c_8c75;

#[test]
fn per_key_reproduces_the_pre_seam_rule_on_random_families() {
    let (h, credible, total) = per_key_families();
    eprintln!("digest {h:#018x}, {credible} credible of {total}");
    // Not vacuous: both outcomes occur often.
    assert!(
        credible > total / 20 && credible < total / 2,
        "{credible} of {total}"
    );
    assert_eq!(h, PRE_SEAM_DIGEST, "digest {h:#018x}");
}

// ---- the seam -------------------------------------------------------------------------------

use profile_core::stats::posterior::{lower_bound, posterior};
use profile_core::stats::priority::{EstimateReason, estimate_weakness_unflagged_by, flag_family};

/// A hand-built estimate of `key` that is `ok`, with `p = 1 - confidence`, excess `excess`, a
/// posterior whose 80% range lies above the median, trainability 0.5 and no fatigue.
fn hand(key: WeaknessKey, p: f64, excess: f64) -> WeaknessEstimate {
    WeaknessEstimate {
        key,
        k: 40.0,
        n: 400.0,
        n_unweighted: 400.0,
        k_unweighted: 40.0,
        posterior: posterior(40.0, 400.0, 0.02, 100.0),
        band_median: Some(0.02),
        band_p40: Some(0.017),
        percentile: Some(90.0),
        confidence: 1.0 - p,
        excess,
        trainability: 0.5,
        priority: 0.0,
        fatigue: 0.0,
        precise: true,
        min_evidence_met: true,
        reason: EstimateReason::Ok,
        credible: false,
        model_baseline: false,
        invalid_points: 0,
    }
}

/// 17 keys with these p-values, in key order, every excess 0.05; the rest of the 17 get p = 1.
fn family(ps: &[f64]) -> Vec<WeaknessEstimate> {
    RANKABLE
        .iter()
        .enumerate()
        .map(|(i, &key)| hand(key, ps.get(i).copied().unwrap_or(1.0), 0.05))
        .collect()
}

fn flagged(mut v: Vec<WeaknessEstimate>, rule: FlagRule) -> Vec<&'static str> {
    flag_family(&mut v, &rule);
    for e in &v {
        let want = if e.credible {
            e.excess * e.trainability * e.confidence * (1.0 - e.fatigue)
        } else {
            0.0
        };
        assert_eq!(e.priority.to_bits(), want.to_bits(), "{e:?}");
    }
    v.iter()
        .filter(|e| e.credible)
        .map(|e| e.key.as_str())
        .collect()
}

const HOLM: FlagRule = FlagRule::Holm {
    alpha: 0.05,
    min_excess: 0.02,
};
const BH: FlagRule = FlagRule::Bh {
    q: 0.05,
    min_excess: 0.02,
};

/// Hand-computed, m = 17, alpha = q = 0.05, in key order W1, W2, W3.shallow, W3.deep, W4.missed,
/// W4.allowed, W5, ... The p-values are not in key order, so the sort matters.
///
/// p = (0.0035, 0.5, 0.001, 0.02, 0.004, 0.002, 1, ...). Sorted: 0.001 (W3.shallow), 0.002
/// (W4.allowed), 0.0035 (W1), 0.004 (W4.missed), 0.02 (W3.deep), 0.5 (W2).
/// - Holm's thresholds 0.05/17 = 0.00294, 0.05/16 = 0.00313, 0.05/15 = 0.00333: the first two
///   pass, 0.0035 fails and Holm stops.
/// - BH's thresholds k 0.05/17 = 0.00294, 0.00588, 0.00882, 0.01176, 0.01471: the first four pass,
///   0.02 fails, and so does every later one, so BH keeps the first four.
#[test]
fn holm_and_bh_select_the_hand_computed_keys() {
    let ps = [0.0035, 0.5, 0.001, 0.02, 0.004, 0.002];
    assert_eq!(flagged(family(&ps), HOLM), ["W3.shallow", "W4.allowed"]);
    assert_eq!(
        flagged(family(&ps), BH),
        ["W1", "W3.shallow", "W4.missed", "W4.allowed"]
    );
    // The champion's per-key rule reads the interval, not p: every key's range lies above.
    assert_eq!(
        flagged(family(&ps), PipelineSpec::champion().flag).len(),
        17
    );
}

/// BH steps up: p = (0.004, 0.005, 0.008, 0.0115) has its smallest above 0.05/17 = 0.00294, yet the
/// fourth is below 4 x 0.05/17 = 0.01176, so all four are kept. Holm keeps none.
#[test]
fn bh_steps_up_and_holm_steps_down() {
    let ps = [0.004, 0.005, 0.008, 0.0115];
    assert_eq!(flagged(family(&ps), HOLM), Vec::<&str>::new());
    assert_eq!(
        flagged(family(&ps), BH),
        ["W1", "W2", "W3.shallow", "W3.deep"]
    );
    // At q = 0.2 the thresholds are k 0.2/17: 0.0118, 0.0235, ...: all four pass.
    let loose = FlagRule::Bh {
        q: 0.2,
        min_excess: 0.02,
    };
    assert_eq!(flagged(family(&ps), loose).len(), 4);
}

/// The floor applies under every rule: a selected key whose excess is below `min_excess` is not
/// credible, and it still counts in the family (m stays 17).
#[test]
fn min_excess_applies_under_every_rule() {
    let ps = [0.0035, 0.5, 0.001, 0.02, 0.004, 0.002];
    let mut v = family(&ps);
    v[2].excess = 0.019; // W3.shallow, the smallest p
    let champion = PipelineSpec::champion().flag;
    for (rule, want) in [
        (HOLM, vec!["W4.allowed"]),
        (BH, vec!["W1", "W4.missed", "W4.allowed"]),
    ] {
        assert_eq!(flagged(v.clone(), rule), want, "{rule:?}");
    }
    let per_key = flagged(v.clone(), champion);
    assert_eq!(per_key.len(), 16);
    assert!(!per_key.contains(&"W3.shallow"));
    // A floor of 0 lets it back in.
    for rule in [
        FlagRule::Holm {
            alpha: 0.05,
            min_excess: 0.0,
        },
        FlagRule::Bh {
            q: 0.05,
            min_excess: 0.0,
        },
        FlagRule::PerKey {
            level: 0.8,
            min_excess: 0.0,
        },
    ] {
        assert!(flagged(v.clone(), rule).contains(&"W3.shallow"), "{rule:?}");
    }
}

/// A key that is not `ok` is never flagged and counts as p = 1, whatever its confidence says.
#[test]
fn only_ok_estimates_are_flagged() {
    let ps = [0.0001, 0.0001];
    let mut v = family(&ps);
    v[1].reason = EstimateReason::NoEvents;
    for rule in [HOLM, BH, PipelineSpec::champion().flag] {
        let got = flagged(v.clone(), rule);
        assert!(
            got.contains(&"W1") && !got.contains(&"W2"),
            "{rule:?} {got:?}"
        );
    }
}

/// Fatigue scales the priority under a family rule as it does per key.
#[test]
fn the_priority_keeps_its_fatigue() {
    let mut v = family(&[0.0001]);
    v[0].fatigue = 0.25;
    flag_family(&mut v, &HOLM);
    assert!(v[0].credible);
    assert_eq!(v[0].priority, 0.05 * 0.5 * v[0].confidence * 0.75);
}

/// The per-key rule decided on a whole family is the per-key rule decided on each key alone, and
/// equals the rule written out (ADR 0101), over the digest's random families.
#[test]
fn per_key_on_a_family_is_per_key_on_each_key() {
    for seed in 1..=FAMILIES {
        let mut rng = Rng::new(seed);
        let spec = random_per_key_spec(&mut rng);
        let FlagRule::PerKey { level, min_excess } = spec.flag else {
            unreachable!()
        };
        let inputs: Vec<_> = RANKABLE
            .iter()
            .map(|&key| (key, random_input(&mut rng, key)))
            .collect();
        let mut fam: Vec<_> = inputs
            .iter()
            .map(|x| estimate_weakness_unflagged_by(&input(x), &spec))
            .collect();
        assert!(fam.iter().all(|e| !e.credible && e.priority == 0.0));
        flag_family(&mut fam, &spec.flag);
        for (x, e) in inputs.iter().zip(&fam) {
            let alone = estimate_weakness_by(&input(x), &spec);
            assert_eq!(&alone, e, "seed {seed}");
            let above = e
                .band_median
                .is_some_and(|m| lower_bound(&e.posterior, level) > m);
            let want = e.reason == EstimateReason::Ok && above && e.excess >= min_excess;
            assert_eq!(e.credible, want, "seed {seed} {e:?}");
        }
    }
}

fn input((key, r): &(WeaknessKey, RandomInput)) -> EstimateInput<'_> {
    EstimateInput {
        key: *key,
        points: &r.points,
        games_in_window: r.games,
        band: r.band,
        reference: r.reference.as_ref(),
        fatigue: r.fatigue,
    }
}

#[test]
fn a_family_spec_validates_and_round_trips() {
    for (rule, json) in [
        (HOLM, r#"{"alpha":0.05,"min_excess":0.02,"rule":"holm"}"#),
        (BH, r#"{"min_excess":0.02,"q":0.05,"rule":"bh"}"#),
    ] {
        let spec = PipelineSpec {
            name: "family".to_owned(),
            flag: rule,
            ..PipelineSpec::champion()
        };
        assert_eq!(spec.validate(), Ok(()));
        assert_eq!(serde_json::to_value(rule).unwrap().to_string(), json);
        assert_eq!(serde_json::from_str::<FlagRule>(json).unwrap(), rule);
    }
    for bad in [
        FlagRule::Holm {
            alpha: 0.0,
            min_excess: 0.02,
        },
        FlagRule::Holm {
            alpha: 1.0,
            min_excess: 0.02,
        },
        FlagRule::Bh {
            q: f64::NAN,
            min_excess: 0.02,
        },
        FlagRule::Bh {
            q: 0.05,
            min_excess: -1.0,
        },
    ] {
        let spec = PipelineSpec {
            name: "bad".to_owned(),
            flag: bad,
            ..PipelineSpec::champion()
        };
        assert!(spec.validate().is_err(), "{bad:?}");
    }
    // A family rule's parameters are required.
    assert!(serde_json::from_str::<FlagRule>(r#"{"rule":"holm","alpha":0.05}"#).is_err());
}
