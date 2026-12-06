//! The pipeline benchmark, Tier 1 (ADR 0100, `docs/benchmark.md`): synthetic players with
//! injected flaws of known rates, run through the real analysis, enrichment, profile engine and
//! CoachingInput, then scored on diagnosis, calibration, plan targeting, data efficiency and
//! stability.

pub mod depth;
pub mod flaws;
pub mod generate;
pub mod harness;
pub mod kpi;
pub mod lab;
pub mod lab_rules;
pub mod memo;
pub mod observe;
pub mod policy;
pub mod reference;
pub mod results;
pub mod run;
pub mod suite;

/// The pipeline specs (ADR 0120) and the prior rules `ALGO_VARIANT` selects (EXP-0006),
/// re-exported for the `cli`.
pub use profile_core::pipeline;
pub use profile_core::stats::variant;

/// The variant named by `ALGO_VARIANT` as a spec (the champion with that prior rule, the shim
/// of ADR 0120), or `None` when it is unset or empty.
pub fn variant_from_env(
    value: Option<String>,
) -> Result<Option<(String, pipeline::PipelineSpec)>, String> {
    match value.map(|v| v.trim().to_owned()) {
        None => Ok(None),
        Some(v) if v.is_empty() => Ok(None),
        Some(v) => pipeline::PipelineSpec::from_variant(&v).map(|spec| Some((v, spec))),
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn algo_variant_from_the_environment() {
        assert_eq!(variant_from_env(None), Ok(None));
        assert_eq!(variant_from_env(Some("  ".into())), Ok(None));
        assert_eq!(
            variant_from_env(Some("challenger".into())),
            Ok(Some((
                "challenger".to_owned(),
                pipeline::PipelineSpec {
                    name: "variant:challenger".to_owned(),
                    prior: variant::PriorRule::CHALLENGER,
                    ..pipeline::PipelineSpec::champion()
                }
            )))
        );
        assert!(variant_from_env(Some("bogus".into())).is_err());
    }
}
