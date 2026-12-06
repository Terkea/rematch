//! The pipeline spec (ADR 0120, section 1): one choice per stage of the estimate and the ranking.
//!
//! A [`PipelineSpec`] names the estimation prior ([`PriorRule`], ADR 0111), the flagging rule
//! ([`FlagRule`]: which estimates are credible enough to rank) and the ranking excess
//! ([`ExcessRule`]). [`PipelineSpec::champion`] is production's rules; the worker passes it, and
//! every function that estimates takes the spec (or the part it needs) explicitly, so no output
//! depends on process state. `cli lab … --pipeline spec.json` runs any spec, and the algorithm
//! manifest embeds the champion (`components.pipeline`, `algorithm/pipelines/champion.json`):
//! `algo::with_spec` gives each spec its own algorithm id.
//!
//! The JSON form is serde's, with the rules tagged by `rule` and unknown fields refused;
//! [`PipelineSpec::canonical`] is its sorted, whitespace-free text. Later stages (the focus, the
//! trainer, the detectors) join the spec as they become selectable.

use serde::{Deserialize, Serialize};

use crate::stats::intervals::INTERVAL_LEVEL;
use crate::stats::priority::RANK_MIN_EXCESS_PER_GAME;
use crate::stats::variant::{self, PriorRule};

/// The name of production's spec.
pub const CHAMPION_NAME: &str = "champion";

/// Which estimates are flagged (`credible`, ADR 0101), so ranked. The decision is taken by
/// [`crate::stats::priority::flag_family`] once every key of a profile is estimated, so a rule
/// may decide across the keys together. Under every rule only an `ok` estimate whose excess is
/// at least `min_excess` points a game is flagged.
///
/// The family rules read a per-key p-value surrogate, `p = 1 - confidence`, the posterior chance
/// that the true rate is at or below the benchmark's median (`algorithm/MATH.md`, A6). The family
/// is the profile's rankable estimates; one that is not `ok` counts with `p = 1`.
/// Not yet: a hierarchical rule that pools the keys' rates (`Hierarchical { tau }`, ADR 0120).
#[derive(Clone, Copy, Debug, PartialEq, Serialize, Deserialize)]
#[serde(tag = "rule", rename_all = "snake_case", deny_unknown_fields)]
pub enum FlagRule {
    /// Each key on its own: its `level` equal-tailed interval lies above the benchmark's median
    /// and its excess is at least `min_excess` points a game. The champion is `{0.8, 0.02}`.
    PerKey { level: f64, min_excess: f64 },
    /// Holm's step-down procedure at family-wise level `alpha` over the family's p-values.
    Holm { alpha: f64, min_excess: f64 },
    /// Benjamini-Hochberg's step-up procedure at false discovery rate `q`.
    Bh { q: f64, min_excess: f64 },
}

impl FlagRule {
    /// The ranking floor: the least excess, in points a game, a flagged estimate has.
    pub fn min_excess(&self) -> f64 {
        match *self {
            FlagRule::PerKey { min_excess, .. }
            | FlagRule::Holm { min_excess, .. }
            | FlagRule::Bh { min_excess, .. } => min_excess,
        }
    }
}

/// The points a flagged weakness costs a game beyond its benchmark (the ranking's excess).
#[derive(Clone, Copy, Debug, PartialEq, Eq, Serialize, Deserialize)]
#[serde(tag = "rule", rename_all = "snake_case", deny_unknown_fields)]
pub enum ExcessRule {
    /// `max(0, mean - median) * chances a game * the benchmark's EPL per event`.
    PerTypeEpl,
}

/// One choice per stage (module docs).
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct PipelineSpec {
    pub name: String,
    pub prior: PriorRule,
    pub flag: FlagRule,
    pub excess: ExcessRule,
}

/// The champion's flagging rule: the 80% interval and ADR 0101's floor.
pub const CHAMPION_FLAG: FlagRule = FlagRule::PerKey {
    level: INTERVAL_LEVEL,
    min_excess: RANK_MIN_EXCESS_PER_GAME,
};

impl PipelineSpec {
    /// Production's rules.
    pub fn champion() -> PipelineSpec {
        PipelineSpec {
            name: CHAMPION_NAME.to_owned(),
            prior: PriorRule::CHAMPION,
            flag: CHAMPION_FLAG,
            excess: ExcessRule::PerTypeEpl,
        }
    }

    /// The `ALGO_VARIANT` shim (ADR 0111): the champion with the variant's prior rule, so frozen
    /// analyses that set it still run. `champion` is the champion itself; any other name is
    /// `variant:<name>`.
    pub fn from_variant(name: &str) -> Result<PipelineSpec, String> {
        let name = name.trim();
        let prior = variant::parse(name)?;
        if name == CHAMPION_NAME {
            return Ok(PipelineSpec::champion());
        }
        Ok(PipelineSpec {
            name: format!("variant:{name}"),
            prior,
            ..PipelineSpec::champion()
        })
    }

    /// Sorted keys, no whitespace: the form the manifest hashes.
    pub fn canonical(&self) -> String {
        serde_json::to_value(self)
            .map(|v| v.to_string())
            .unwrap_or_default()
    }

    /// `Err` names the first rule the estimate cannot run.
    pub fn validate(&self) -> Result<(), String> {
        if self.name.trim().is_empty() {
            return Err("a pipeline needs a name".to_owned());
        }
        let p = &self.prior;
        if let Some(g) = p.prior_games
            && !(g.is_finite() && g > 0.0)
        {
            return Err(format!("prior.prior_games must be positive, not {g}"));
        }
        if p.dispersion && !p.effective_counts {
            return Err("prior.dispersion needs prior.effective_counts".to_owned());
        }
        let (name, value) = match self.flag {
            FlagRule::PerKey { level, .. } => ("level", level),
            FlagRule::Holm { alpha, .. } => ("alpha", alpha),
            FlagRule::Bh { q, .. } => ("q", q),
        };
        if !(value > 0.0 && value < 1.0) {
            return Err(format!("flag.{name} must be in (0, 1), not {value}"));
        }
        let min_excess = self.flag.min_excess();
        if !(min_excess.is_finite() && min_excess >= 0.0) {
            return Err(format!(
                "flag.min_excess must be finite and at least 0, not {min_excess}"
            ));
        }
        match self.excess {
            ExcessRule::PerTypeEpl => {}
        }
        Ok(())
    }
}
