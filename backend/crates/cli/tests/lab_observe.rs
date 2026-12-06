//! `cli lab observe` (EXP-0009): a Lichess game's weakness observations from Lichess's own
//! evaluations, through the production feature path with no enrichment. Only the keys whose
//! detectors need no enrichment input come back, a game that cannot be observed carries its error
//! without stopping the batch, and the response is the schema's.

use std::path::PathBuf;

use bench::depth::GivenSearch;
use bench::lab::SCHEMA_VERSION;
use bench::observe::{EVAL_ONLY_KEYS, ObserveGame, ObserveRequest, observe};
use chess_core::{Color, EngineScore};
use cli::lab_cmd::{algorithm_id, run_depth, to_output};
use serde_json::{Value, json};

const START: &str = "rnbqkbnr/pppppppp/8/8/8/8/PPPPPPPP/RNBQKBNR w KQkq - 0 1";

/// Scholar's mate with clocks: Black's 3...Nf6 allows mate in one, White's 4.Qxf7# takes it.
const MATE: &str = "[Event \"t\"]\n[Result \"1-0\"]\n\n1. e4 { [%clk 0:10:00] } e5 { [%clk 0:10:00] } \
2. Bc4 { [%clk 0:09:58] } Nc6 { [%clk 0:09:57] } 3. Qh5 { [%clk 0:09:55] } Nf6 { [%clk 0:09:50] } \
4. Qxf7# { [%clk 0:09:53] } 1-0\n";

/// A short game that does not end on the board; Lichess scores 3...Nd4 as losing for Black.
const OPEN: &str = "[Event \"t\"]\n[Result \"*\"]\n\n1. e4 { [%clk 0:10:00] } e5 { [%clk 0:10:00] } \
2. Nf3 { [%clk 0:09:58] } Nc6 { [%clk 0:09:57] } 3. Bc4 { [%clk 0:09:55] } Nd4 { [%clk 0:09:50] } *\n";

fn cp(v: i32) -> Option<EngineScore> {
    Some(EngineScore::Cp(v))
}

fn game(id: &str, pgn: &str, evals: Vec<Option<EngineScore>>, sides: Vec<Color>) -> ObserveGame {
    ObserveGame {
        id: id.to_owned(),
        pgn: pgn.to_owned(),
        base_seconds: 600,
        increment_seconds: 0,
        lichess_evals: evals,
        sides,
        white_rating: Some(1500),
        black_rating: Some(1500),
        termination: Some("Normal".to_owned()),
    }
}

fn request(games: Vec<ObserveGame>) -> ObserveRequest {
    ObserveRequest {
        schema_version: SCHEMA_VERSION.to_owned(),
        games,
        searches: vec![GivenSearch {
            fen: START.to_owned(),
            score: EngineScore::Cp(20),
            best_uci: Some("e2e4".to_owned()),
        }],
    }
}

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

#[tokio::test]
async fn a_mate_allowed_and_an_early_blunder_are_counted_from_lichess_evaluations() {
    // The final position is mate: production scores it without a search, so Lichess gives none.
    let mate_evals = vec![
        cp(20),
        cp(20),
        cp(20),
        cp(20),
        cp(0),
        Some(EngineScore::Mate(1)),
        None,
    ];
    let open_evals = vec![cp(20), cp(20), cp(20), cp(20), cp(20), cp(400)];
    let req = request(vec![
        game("mate", MATE, mate_evals, vec![Color::White, Color::Black]),
        game("open", OPEN, open_evals, vec![Color::Black]),
    ]);
    let out = observe(&req, algorithm_id()).await.expect("observe");
    let mate = &out.games[0];
    assert_eq!(mate.error, None);
    let (white, black) = (&mate.sides[0], &mate.sides[1]);
    assert_eq!((white.color, black.color), (Color::White, Color::Black));
    let allowed = &black.keys["W4.allowed"];
    assert_eq!(allowed.events, 1, "3...Nf6 allows mate in one");
    let missed = &white.keys["W4.missed"];
    assert_eq!(
        (missed.events, missed.opportunities),
        (0, 1),
        "4.Qxf7# takes it"
    );
    assert_eq!(white.moves, 4);
    let traps = &out.games[1].sides[0].keys["W7.traps"];
    assert_eq!(
        (traps.events, traps.opportunities),
        (1, 1),
        "3...Nd4 by ply 20"
    );
    assert_eq!(out.games[1].sides[0].blunders, 1);
    let names: Vec<&str> = EVAL_ONLY_KEYS.iter().map(|k| k.as_str()).collect();
    for g in &out.games {
        for s in &g.sides {
            for k in s.keys.keys() {
                assert!(names.contains(&k.as_str()), "{k} needs the enrichment");
            }
        }
    }
    schema_check("ObserveResponse", &to_output(&out).expect("json"));
}

#[tokio::test]
async fn a_game_that_cannot_be_observed_carries_its_error_and_the_batch_goes_on() {
    // No evaluation after 2...Nc6 and no search given for it.
    let gap = vec![cp(20), cp(20), cp(20), None, cp(20), cp(400)];
    let ok = vec![cp(20), cp(20), cp(20), cp(20), cp(20), cp(400)];
    let req = request(vec![
        game("gap", OPEN, gap, vec![Color::White]),
        game("ok", OPEN, ok, vec![Color::White]),
    ]);
    let input = serde_json::to_string(&req).expect("json");
    schema_check("ObserveRequest", &input);
    let out: Value =
        serde_json::from_str(&run_depth("observe", &input).await.expect("observe")).expect("JSON");
    assert!(out["games"][0]["error"].is_string());
    assert_eq!(out["games"][0]["sides"], json!([]));
    assert!(out["games"][1]["error"].is_null());
    assert_eq!(out["games"][1]["sides"][0]["color"], "white");
}

#[tokio::test]
async fn an_evaluation_list_of_the_wrong_length_is_an_error_not_a_shift() {
    let short = vec![cp(20), cp(20), cp(20), cp(20), cp(400)];
    let out = observe(
        &request(vec![game("short", OPEN, short, vec![Color::White])]),
        algorithm_id(),
    )
    .await
    .expect("observe");
    assert_eq!(
        out.games[0].error.as_deref(),
        Some("5 evaluations for 6 plies")
    );
}

/// The request of the golden file: both sides of the mate game and Black in the open one.
fn golden_request() -> ObserveRequest {
    let mate_evals = vec![
        cp(20),
        cp(20),
        cp(20),
        cp(20),
        cp(0),
        Some(EngineScore::Mate(1)),
        None,
    ];
    let open_evals = vec![cp(20), cp(20), cp(20), cp(20), cp(20), cp(400)];
    request(vec![
        game("mate", MATE, mate_evals, vec![Color::White, Color::Black]),
        game("open", OPEN, open_evals, vec![Color::White, Color::Black]),
    ])
}

/// The pretty response without its `"epl": ...` lines (and the comma each leaves before it):
/// what the response was before `epl` was added, byte for byte.
fn without_epl(pretty: &str) -> String {
    let is_epl = |l: &str| l.trim_start().starts_with("\"epl\": ");
    let lines: Vec<&str> = pretty.split_inclusive('\n').collect();
    let mut text = String::with_capacity(pretty.len());
    for (i, line) in lines.iter().enumerate() {
        if is_epl(line) {
            continue;
        }
        match lines.get(i + 1) {
            Some(next) if is_epl(next) => {
                let body = line.trim_end_matches('\n');
                text.push_str(body.strip_suffix(',').unwrap_or(body));
                text.push('\n');
            }
            _ => text.push_str(line),
        }
    }
    text
}

/// EXP-0009 reads each side's accuracy, moves, judgement counts and each key's events and
/// opportunities. `lab/fixtures/golden/observe-response.json` was written by the cli before
/// `epl` existed (`OBSERVE_GOLDEN_WRITE=1`); with each key's `epl` line removed, today's response
/// is that file byte for byte, so the added field changes nothing EXP-0009 reads (ADR 0124).
#[tokio::test]
async fn the_fields_exp_0009_reads_are_the_golden_file_byte_for_byte() {
    let golden = PathBuf::from(env!("CARGO_MANIFEST_DIR"))
        .join("../../../lab/fixtures/golden/observe-response.json");
    let out = observe(&golden_request(), "ALGORITHM_ID")
        .await
        .expect("observe");
    let text = without_epl(&to_output(&out).expect("json"));
    if std::env::var_os("OBSERVE_GOLDEN_WRITE").is_some() {
        std::fs::write(&golden, &text).expect("write the golden file");
    }
    let want = std::fs::read_to_string(&golden)
        .expect("the golden file")
        .replace("\r\n", "\n");
    assert_eq!(text, want, "a field EXP-0009 reads changed");
}

/// Each key's `epl` is production's: `GameObservation.binomial[k].epl`, each move's ΔW going to
/// the first key of `EPL_PRECEDENCE` that claims it.
#[tokio::test]
async fn each_key_carries_the_points_lost_by_the_production_attribution() {
    let out: Value = serde_json::from_str(
        &to_output(
            &observe(&golden_request(), algorithm_id())
                .await
                .expect("observe"),
        )
        .expect("json"),
    )
    .expect("JSON");
    // 3...Nd4 in the open game: Black's win% falls from W(-20) to W(-400), all of it W7.traps's.
    let black = &out["games"][1]["sides"][1];
    let w = |cp: i32| chess_core::score::win_percent(EngineScore::Cp(cp));
    let drop = (w(400) - w(20)) / 100.0;
    let traps = black["keys"]["W7.traps"]["epl"]
        .as_f64()
        .expect("W7.traps epl");
    assert!((traps - drop).abs() < 1e-9, "{traps} != {drop}");
    // 3...Nf6 allows mate: W4.allowed comes before W7.traps in the precedence, so the ply's ΔW
    // is W4.allowed's and W7.traps keeps none of it.
    let black = &out["games"][0]["sides"][1];
    let allowed = black["keys"]["W4.allowed"]["epl"]
        .as_f64()
        .expect("W4.allowed epl");
    assert!(allowed > 0.0, "the mate allowed costs points");
    if let Some(t) = black["keys"].get("W7.traps") {
        assert_eq!(t["epl"].as_f64(), Some(0.0), "claimed by W4.allowed first");
    }
    for g in out["games"].as_array().expect("games") {
        for s in g["sides"].as_array().expect("sides") {
            for (k, c) in s["keys"].as_object().expect("keys") {
                let e = c["epl"].as_f64().unwrap_or(f64::NAN);
                assert!(e.is_finite() && e >= 0.0, "{k}: epl {e}");
            }
        }
    }
    schema_check("ObserveResponse", &to_output(&out).expect("json"));
}
