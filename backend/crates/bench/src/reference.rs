//! The band reference over supplied key counts (T2, ADR 0124): `cli lab reference`.
//!
//! T2 needs the reference a player's band had before the split time, built from the lab's own
//! observed games (`cli lab observe`), not from a stored build. This is production's
//! aggregation, called, not copied: each supplied side becomes a
//! `profile::reference_aggregate::ReferenceSide` whose metrics hold only its weakness counts, and
//! `aggregate_band_reference_report`, the function the reference build runs
//! (`profile::reference_jobs`), aggregates them. Every game counts once (`Weighting::Games`), as
//! in the Lichess band reference.
//!
//! Only the weakness rows come back: the sides carry no other metric, so the catalogue's other
//! rows would describe empty metrics. Each cell also says how many sides it pooled (`games`), so
//! the caller can turn a row into points lost per game of the cell
//! (`pooled_rate * opps_per_game * epl_per_event * n_games / games`), which counts a game without
//! the key as no loss.
//!
//! Bad input is refused, never counted: an unknown or non-binomial key, more events than
//! opportunities, or a negative or non-finite `epl`. So production's skip counts are 0 for
//! these rows and are not returned.
//!
//! None of this changes the product: the aggregation is only called.

use std::collections::BTreeMap;

use chess_core::{Color, TimeClass};
use profile::analyse_features::{parse_time_class, player_score};
use profile::reference_aggregate::{ReferenceSide, aggregate_band_reference_report};
use profile_core::types::{
    Band, BandReferenceStat, BinomialObs, GameContext, MetricId, PLAYER_GAME_METRICS_VERSION,
    PlatformId, PlayerGameMetrics, Side, WeaknessKey,
};
use serde::{Deserialize, Serialize};
use time::OffsetDateTime;
use uuid::Uuid;

use crate::lab::check_version;
use crate::observe::KeyCount;

/// One observed side of one game.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ReferenceGameSide {
    /// The player's pseudonym: a player's games pool into one player of the cell.
    pub player: String,
    pub band: Band,
    pub time_class: String,
    pub color: Color,
    pub player_rating: i32,
    pub opponent_rating: i32,
    /// The side's binomial keys with at least one opportunity (`observe`'s `keys`).
    pub keys: BTreeMap<String, KeyCount>,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
#[serde(deny_unknown_fields)]
pub struct ReferenceRequest {
    pub schema_version: String,
    pub sides: Vec<ReferenceGameSide>,
}

/// One band × time class × side cell.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct ReferenceCell {
    pub band: Band,
    pub time_class: String,
    /// `both`, `white` or `black`.
    pub side: String,
    /// The sides the cell pooled.
    pub games: u32,
    /// The cell's weakness rows, in catalogue order.
    pub stats: Vec<BandReferenceStat>,
}

#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct ReferenceResponse {
    pub schema_version: String,
    pub algorithm_id: String,
    /// Ordered by band, time class and side (`both`, `white`, `black`), as production orders
    /// its rows.
    pub cells: Vec<ReferenceCell>,
}

fn side_of(i: usize, s: &ReferenceGameSide) -> anyhow::Result<ReferenceSide> {
    let at = || format!("sides[{i}]");
    let tc: TimeClass = parse_time_class(&s.time_class)
        .ok_or_else(|| anyhow::anyhow!("{}: unknown time_class {:?}", at(), s.time_class))?;
    let mut weakness = BTreeMap::new();
    for (name, c) in &s.keys {
        let key: WeaknessKey = name
            .parse()
            .map_err(|_| anyhow::anyhow!("{}: unknown key {name:?}", at()))?;
        anyhow::ensure!(key.is_binomial(), "{}: {name} is not a binomial key", at());
        anyhow::ensure!(
            c.events <= c.opportunities,
            "{}: {name} has {} events for {} opportunities",
            at(),
            c.events,
            c.opportunities
        );
        anyhow::ensure!(
            c.epl.is_finite() && c.epl >= 0.0,
            "{}: {name} has epl {}",
            at(),
            c.epl
        );
        weakness.insert(
            key,
            BinomialObs {
                events: c.events,
                opportunities: c.opportunities,
                epl: c.epl,
                exemplar_plies: vec![],
            },
        );
    }
    let metrics = PlayerGameMetrics {
        version: PLAYER_GAME_METRICS_VERSION,
        player_rating: Some(s.player_rating),
        opponent_rating: Some(s.opponent_rating),
        weakness,
        ..PlayerGameMetrics::default()
    };
    // The weakness rows read only the metrics, the colour and the two ratings; the rest of the
    // context is what a reference game without a result would carry.
    let ctx = GameContext {
        game_id: Uuid::nil(),
        platform_game_id: String::new(),
        platform: PlatformId::Lichess,
        played_at: OffsetDateTime::UNIX_EPOCH,
        time_class: tc,
        base_seconds: None,
        increment_seconds: None,
        rated: true,
        player_color: s.color,
        player_rating: Some(s.player_rating),
        opponent_rating: Some(s.opponent_rating),
        result: "*".to_owned(),
        score: player_score("*", s.color),
        termination: None,
        accuracy: None,
        protocol: engine::ANALYSIS_PROTOCOL.to_owned(),
    };
    Ok(ReferenceSide {
        player_hash: s.player.clone(),
        band: s.band,
        tc,
        player_rating: s.player_rating,
        opponent_rating: s.opponent_rating,
        metrics,
        ctx,
    })
}

/// The production [`ReferenceSide`]s of a request: what `cli lab reference` aggregates.
pub fn reference_sides(req: &ReferenceRequest) -> anyhow::Result<Vec<ReferenceSide>> {
    check_version(&req.schema_version)?;
    req.sides
        .iter()
        .enumerate()
        .map(|(i, s)| side_of(i, s))
        .collect()
}

/// `cli lab reference`.
pub fn reference(req: &ReferenceRequest, algorithm_id: &str) -> anyhow::Result<ReferenceResponse> {
    let sides = reference_sides(req)?;
    let band_pos = |b: Band| Band::ALL.iter().position(|x| *x == b).unwrap_or(0);
    // The cells production forms (`aggregate_band_reference_report`): every side in `Both` and
    // in its colour's side, keyed in the same order.
    let mut cells: BTreeMap<(usize, &'static str, Side), ReferenceCell> = BTreeMap::new();
    for s in &sides {
        for side in [Side::Both, Side::of(s.ctx.player_color)] {
            cells
                .entry((band_pos(s.band), s.tc.as_str(), side))
                .or_insert_with(|| ReferenceCell {
                    band: s.band,
                    time_class: s.tc.as_str().to_owned(),
                    side: side.as_str().to_owned(),
                    games: 0,
                    stats: vec![],
                })
                .games += 1;
        }
    }
    let report = aggregate_band_reference_report(&sides);
    for row in report.rows {
        if !matches!(row.stat.metric, MetricId::Weakness(_)) {
            continue;
        }
        let key = (band_pos(row.band), row.time_class.as_str(), row.side);
        let cell = cells
            .get_mut(&key)
            .ok_or_else(|| anyhow::anyhow!("a reference row outside every cell"))?;
        cell.stats.push(row.stat);
    }
    Ok(ReferenceResponse {
        schema_version: crate::lab::SCHEMA_VERSION.to_owned(),
        algorithm_id: algorithm_id.to_owned(),
        cells: cells.into_values().collect(),
    })
}
