//! `cli lab reference` (T2, ADR 0124): production's band-reference aggregation over supplied
//! per-game key counts. The rows are `aggregate_band_reference_report`'s own, the pooled values
//! are the hand-computed ones, each cell counts the sides it pooled, bad input is refused, and
//! the messages are the schema's.

use std::collections::BTreeMap;
use std::path::PathBuf;

use bench::lab::SCHEMA_VERSION;
use bench::observe::KeyCount;
use bench::reference::{ReferenceGameSide, ReferenceRequest, reference, reference_sides};
use chess_core::Color;
use cli::lab_cmd::{run_pure, to_output};
use profile::reference_aggregate::aggregate_band_reference_report;
use profile_core::types::{Band, MetricId, Side};
use serde_json::{Value, json};

fn schema_check(message: &str, doc: &str) {
    let lab = PathBuf::from(env!("CARGO_MANIFEST_DIR")).join("../../../lab");
    let mut schema: Value = serde_json::from_str(
        &std::fs::read_to_string(lab.join("schemas/lab-v1.schema.json")).expect("schema"),
    )
    .expect("schema JSON");
    schema["$ref"] = json!(format!("#/$defs/{message}"));
    let v = jsonschema::options().build(&schema).expect("compiles");
    let doc: Value = serde_json::from_str(doc).expect("JSON");
    let errors: Vec<String> = v.iter_errors(&doc).map(|e| e.to_string()).collect();
    assert!(errors.is_empty(), "{message}: {errors:?}");
}

fn count(events: u32, opportunities: u32, epl: f64) -> KeyCount {
    KeyCount {
        events,
        opportunities,
        epl,
    }
}

fn side(player: &str, color: Color, keys: &[(&str, KeyCount)]) -> ReferenceGameSide {
    ReferenceGameSide {
        player: player.to_owned(),
        band: Band::B1,
        time_class: "rapid".to_owned(),
        color,
        player_rating: 1500,
        opponent_rating: 1500,
        keys: keys
            .iter()
            .map(|(k, c)| ((*k).to_owned(), c.clone()))
            .collect::<BTreeMap<_, _>>(),
    }
}

/// Player a: two games as White; player b: two as Black, one of them without W4.missed.
fn request() -> ReferenceRequest {
    ReferenceRequest {
        schema_version: SCHEMA_VERSION.to_owned(),
        sides: vec![
            side("a", Color::White, &[("W4.missed", count(1, 2, 0.3))]),
            side("a", Color::White, &[("W4.missed", count(0, 1, 0.0))]),
            side("b", Color::Black, &[("W4.missed", count(1, 1, 0.5))]),
            side("b", Color::Black, &[("W6", count(1, 1, 0.25))]),
        ],
    }
}

#[test]
fn the_rows_are_the_production_aggregations_own() {
    let req = request();
    let out = reference(&req, "algo-test").expect("reference");
    let report = aggregate_band_reference_report(&reference_sides(&req).expect("sides"));
    let want: Vec<_> = report
        .rows
        .iter()
        .filter(|r| matches!(r.stat.metric, MetricId::Weakness(_)))
        .collect();
    let got: Vec<_> = out
        .cells
        .iter()
        .flat_map(|c| c.stats.iter().map(move |s| (c, s)))
        .collect();
    assert_eq!(got.len(), want.len());
    for ((cell, stat), row) in got.iter().zip(&want) {
        assert_eq!(cell.band, row.band);
        assert_eq!(cell.time_class, row.time_class.as_str());
        assert_eq!(cell.side, row.side.as_str());
        assert_eq!(*stat, &row.stat);
    }
    assert_eq!(
        (
            report.invalid_values,
            report.failed_rows,
            report.stale_sides
        ),
        (0, 0, 0)
    );
}

#[test]
fn pooled_values_are_the_hand_computed_ones_and_each_cell_counts_its_games() {
    let out = reference(&request(), "algo-test").expect("reference");
    let sides: Vec<(&str, u32)> = out
        .cells
        .iter()
        .map(|c| (c.side.as_str(), c.games))
        .collect();
    assert_eq!(sides, [("both", 4), ("white", 2), ("black", 2)]);
    let both = &out.cells[0];
    assert_eq!((both.band, both.time_class.as_str()), (Band::B1, "rapid"));
    let w4 = both
        .stats
        .iter()
        .find(|s| s.metric.to_string() == "weakness:W4.missed")
        .expect("W4.missed row");
    // Σk = 2, Σn = 4, Σepl = 0.8, over the 3 games that had the key.
    assert_eq!(w4.pooled_rate, Some(0.5));
    assert!((w4.epl_per_event.expect("epl") - 0.4).abs() < 1e-12);
    assert!((w4.opps_per_game.expect("opps") - 4.0 / 3.0).abs() < 1e-12);
    assert_eq!((w4.n_players, w4.n_games, w4.low_sample), (2, 3, true));
    // Points lost per game of the cell: Σepl over the cell's 4 games.
    let per_game = w4.pooled_rate.unwrap()
        * w4.opps_per_game.unwrap()
        * w4.epl_per_event.unwrap()
        * f64::from(w4.n_games)
        / f64::from(both.games);
    assert!((per_game - 0.2).abs() < 1e-12);
    let white = &out.cells[1];
    let w6: Vec<_> = white
        .stats
        .iter()
        .filter(|s| s.metric.to_string() == "weakness:W6")
        .collect();
    assert!(w6.is_empty(), "only Black had W6");
    assert_eq!(Side::Both.as_str(), both.side);
}

#[test]
fn bad_input_is_refused_not_counted() {
    let bad = |s: ReferenceGameSide| {
        let req = ReferenceRequest {
            schema_version: SCHEMA_VERSION.to_owned(),
            sides: vec![s],
        };
        reference(&req, "algo-test")
            .expect_err("refused")
            .to_string()
    };
    let e = bad(side("a", Color::White, &[("W4.missed", count(3, 2, 0.1))]));
    assert!(e.contains("3 events for 2 opportunities"), "{e}");
    let e = bad(side("a", Color::White, &[("W99", count(0, 1, 0.0))]));
    assert!(e.contains("unknown key"), "{e}");
    let e = bad(side("a", Color::White, &[("W12", count(0, 1, 0.0))]));
    assert!(e.contains("not a binomial key"), "{e}");
    let e = bad(side("a", Color::White, &[("W6", count(0, 1, -0.1))]));
    assert!(e.contains("epl"), "{e}");
    let mut s = side("a", Color::White, &[]);
    s.time_class = "hyper".to_owned();
    assert!(bad(s).contains("time_class"));
    let mut req = request();
    req.schema_version = "lab-v0".to_owned();
    assert!(reference(&req, "algo-test").is_err());
}

#[test]
fn the_cli_command_speaks_the_schema() {
    let input = serde_json::to_string(&request()).expect("json");
    schema_check("ReferenceRequest", &input);
    let out = run_pure("reference", &input).expect("reference");
    schema_check("ReferenceResponse", &out);
    let parsed: Value = serde_json::from_str(&out).expect("JSON");
    assert_eq!(parsed["schema_version"], SCHEMA_VERSION);
    assert_eq!(
        out,
        to_output(&reference(&request(), cli::lab_cmd::algorithm_id()).expect("reference"))
            .expect("json")
    );
}
