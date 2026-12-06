//! The pipeline spec (ADR 0120, section 1): the champion is today's rules, serialises to one
//! canonical form, and every stage it names is the one the estimate runs.

use profile_core::pipeline::{ExcessRule, FlagRule, PipelineSpec};
use profile_core::stats::intervals::INTERVAL_LEVEL;
use profile_core::stats::priority::{
    EstimateInput, RANK_MIN_EXCESS_PER_GAME, estimate_weakness, estimate_weakness_against_model,
    estimate_weakness_against_model_by, estimate_weakness_by, estimate_weakness_with,
    model_baseline,
};
use profile_core::stats::variant::PriorRule;
use profile_core::types::{Band, BandReferenceStat, MetricId, WeaknessKey};

/// The champion's canonical JSON, written by hand: sorted keys, no whitespace, the flag and
/// excess rules tagged by `rule`.
const CHAMPION_CANONICAL: &str = r#"{"excess":{"rule":"per_type_epl"},"flag":{"level":0.8,"min_excess":0.02,"rule":"per_key"},"name":"champion","prior":{"dispersion":true,"effective_counts":true,"prior_games":2.0}}"#;

#[test]
fn the_champion_is_todays_rules() {
    let c = PipelineSpec::champion();
    assert_eq!(c.name, "champion");
    assert_eq!(c.prior, PriorRule::CHAMPION);
    assert_eq!(
        c.flag,
        FlagRule::PerKey {
            level: INTERVAL_LEVEL,
            min_excess: RANK_MIN_EXCESS_PER_GAME,
        }
    );
    assert_eq!(c.excess, ExcessRule::PerTypeEpl);
    assert_eq!(c.validate(), Ok(()));
}

#[test]
fn the_champion_serialises_stably() {
    let c = PipelineSpec::champion();
    assert_eq!(c.canonical(), CHAMPION_CANONICAL);
    assert_eq!(c.canonical(), PipelineSpec::champion().canonical());
    // Round trip, from the canonical form and from a pretty, reordered one.
    let back: PipelineSpec = serde_json::from_str(CHAMPION_CANONICAL).unwrap();
    assert_eq!(back, c);
    let pretty = r#"{
      "name": "champion",
      "flag": { "rule": "per_key", "min_excess": 0.02, "level": 0.8 },
      "excess": { "rule": "per_type_epl" },
      "prior": { "prior_games": 2, "effective_counts": true, "dispersion": true }
    }"#;
    assert_eq!(serde_json::from_str::<PipelineSpec>(pretty).unwrap(), c);
}

#[test]
fn a_spec_refuses_unknown_fields_and_rules() {
    for bad in [
        r#"{"name":"x","prior":{"prior_games":2,"effective_counts":true,"dispersion":true},"flag":{"rule":"per_key","level":0.8,"min_excess":0.02},"excess":{"rule":"per_type_epl"},"extra":1}"#,
        r#"{"name":"x","prior":{"prior_games":2,"effective_counts":true,"dispersion":true},"flag":{"rule":"hierarchical","tau":0.5},"excess":{"rule":"per_type_epl"}}"#,
        r#"{"name":"x","prior":{"prior_games":2,"effective_counts":true,"dispersion":true,"fast":true},"flag":{"rule":"per_key","level":0.8,"min_excess":0.02},"excess":{"rule":"per_type_epl"}}"#,
        r#"{"name":"x","prior":{"prior_games":2,"effective_counts":true,"dispersion":true},"flag":{"rule":"per_key","level":0.8,"min_excess":0.02}}"#,
    ] {
        assert!(serde_json::from_str::<PipelineSpec>(bad).is_err(), "{bad}");
    }
}

#[test]
fn validate_refuses_rules_the_estimate_cannot_run() {
    let with_flag = |level: f64, min_excess: f64| PipelineSpec {
        flag: FlagRule::PerKey { level, min_excess },
        ..PipelineSpec::champion()
    };
    for (level, min_excess) in [
        (0.0, 0.02),
        (1.0, 0.02),
        (f64::NAN, 0.02),
        (0.8, -0.01),
        (0.8, f64::INFINITY),
    ] {
        assert!(
            with_flag(level, min_excess).validate().is_err(),
            "{level} {min_excess}"
        );
    }
    assert_eq!(with_flag(0.9, 0.0).validate(), Ok(()));
    let prior = |prior: PriorRule| PipelineSpec {
        prior,
        ..PipelineSpec::champion()
    };
    assert!(
        prior(PriorRule {
            prior_games: Some(0.0),
            ..PriorRule::CHAMPION
        })
        .validate()
        .is_err()
    );
    assert!(
        prior(PriorRule {
            effective_counts: false,
            dispersion: true,
            prior_games: None,
        })
        .validate()
        .is_err()
    );
    assert!(
        PipelineSpec {
            name: " ".to_owned(),
            ..PipelineSpec::champion()
        }
        .validate()
        .is_err()
    );
}

#[test]
fn the_algo_variant_shim_selects_the_prior_rule_only() {
    let s = PipelineSpec::from_variant("dev:games=1,ess").unwrap();
    assert_eq!(
        s.prior,
        PriorRule {
            prior_games: Some(1.0),
            effective_counts: true,
            dispersion: false,
        }
    );
    let c = PipelineSpec::champion();
    assert_eq!(s.flag, c.flag);
    assert_eq!(s.excess, c.excess);
    assert_eq!(s.name, "variant:dev:games=1,ess");
    assert_eq!(PipelineSpec::from_variant("champion").unwrap(), c);
    assert_eq!(
        PipelineSpec::from_variant("algo-1").unwrap().prior,
        PriorRule::ALGO_1
    );
    assert!(PipelineSpec::from_variant("lighter").is_err());
}

fn reference(median: f64) -> BandReferenceStat {
    BandReferenceStat {
        metric: MetricId::Weakness(WeaknessKey::W1),
        median,
        p25: median * 0.8,
        p40: median * 0.95,
        p75: median * 1.2,
        pooled_rate: Some(median),
        epl_per_event: Some(0.3),
        opps_per_game: None,
        opp_slope_per_100: None,
        n_players: 100,
        n_games: 5000,
        low_sample: false,
    }
}

/// 40 games, each with 4 chances and 2 events: far above a median of 0.2.
fn points() -> Vec<(f64, f64, f64, f64)> {
    (0..40).map(|g| (2.0, 4.0, 0.0, f64::from(g))).collect()
}

#[test]
fn the_estimate_runs_the_specs_stages() {
    let r = reference(0.2);
    let pts = points();
    let input = EstimateInput {
        key: WeaknessKey::W1,
        points: &pts,
        games_in_window: 40,
        band: Band::B3,
        reference: Some(&r),
        fatigue: 0.0,
    };
    let champion = PipelineSpec::champion();
    let base = estimate_weakness(&input);
    assert!(base.credible, "{base:?}");
    assert_eq!(estimate_weakness_by(&input, &champion), base);
    assert_eq!(estimate_weakness_with(&input, PriorRule::CHAMPION), base);

    // The prior stage: the spec's rule is the one the counts follow.
    let algo1 = PipelineSpec {
        prior: PriorRule::ALGO_1,
        ..champion.clone()
    };
    assert_eq!(
        estimate_weakness_by(&input, &algo1),
        estimate_weakness_with(&input, PriorRule::ALGO_1)
    );

    // The flag stage: an excess floor above this weakness's excess leaves it unflagged, with the
    // same posterior and excess.
    let strict = PipelineSpec {
        flag: FlagRule::PerKey {
            level: INTERVAL_LEVEL,
            min_excess: base.excess * 2.0,
        },
        ..champion.clone()
    };
    let e = estimate_weakness_by(&input, &strict);
    assert!(!e.credible);
    assert_eq!(e.priority, 0.0);
    assert_eq!((e.posterior, e.excess), (base.posterior, base.excess));

    // The level: a 0.999 interval reaches below a median a 0.8 interval clears.
    let near = reference(0.42);
    let near_input = EstimateInput {
        reference: Some(&near),
        ..input
    };
    let at80 = estimate_weakness(&near_input);
    let wide = PipelineSpec {
        flag: FlagRule::PerKey {
            level: 0.999,
            min_excess: 0.0,
        },
        ..champion.clone()
    };
    let at999 = estimate_weakness_by(&near_input, &wide);
    assert!(at80.posterior.interval.low > 0.42, "{at80:?}");
    assert!(!at999.credible, "{at999:?}");
    assert_eq!(at999.posterior, at80.posterior);

    // The evaluation baseline (W5) takes the same stages.
    let w5 = model_baseline(WeaknessKey::W5, Some(1.0)).unwrap();
    let w5_input = EstimateInput {
        key: WeaknessKey::W5,
        reference: Some(&w5),
        ..input
    };
    assert_eq!(
        estimate_weakness_against_model_by(&w5_input, &champion),
        estimate_weakness_against_model(&w5_input)
    );
    assert!(estimate_weakness_against_model_by(&w5_input, &champion).model_baseline);
}
