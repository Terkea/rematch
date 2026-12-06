//! The flagging seam (ADR 0120, section 1; PR2 of the proving ground): which estimates are
//! `credible`, so ranked, is decided by a [`FlagRule`].
//!
//! - `PerKey` is the champion and reproduces the per-key rule of algo-8.0.0 exactly: a digest of
//!   `credible` and `priority` over 4,000 seeded random 17-key families was computed by the
//!   pre-seam build (commit 6774c682) and is pinned here.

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
            let o = (chances * f64::from(games) / n_points as f64).round().max(1.0);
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
    assert!(credible > total / 20 && credible < total / 2, "{credible} of {total}");
    assert_eq!(h, PRE_SEAM_DIGEST, "digest {h:#018x}");
}
