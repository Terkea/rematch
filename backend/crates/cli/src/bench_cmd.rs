//! `cli bench run` (ADR 0100): the Tier 1 pipeline benchmark. It needs `DATABASE_URL` (a
//! throwaway database is created next to it and dropped afterwards) and `STOCKFISH_PATH`.
//! Writes `bench-results.json` and `bench-scorecard.md` into `--out` (default `.`). With
//! `--baseline`, exits 2 when a score regressed beyond the baseline's tolerance, except for the
//! metrics named in `--waive a,b` (the live waivers of docs/ci/gates.json, ADR 0121): those print
//! a warning and do not fail. `--suite-file`
//! runs a suite read from JSON (the `bench::suite::Suite` shape) instead of a named one, for the
//! lab's experiments (ADR 0106). `--record FILE` appends the run's KPIs (ADR 0119) as a
//! `run-record-v1` to the `bench-history-v1` JSON at FILE, creating it when missing. Every run
//! also writes that record, with its provenance, to `run-record.json` in `--out` (`run_record`).
//! `--history DIR --history-kind weekly|release` also writes it to
//! `DIR/runs/<date>-<suite>-<algorithm_id>-<kind>.json`, the layout
//! of the `bench-history` branch (#58, ADR 0119 Amendment 2).
//!
//! `cli bench compare A B [--json] [--force] [--history-ref REF]` differences two runs (records,
//! `bench-results.json` files or `bench-history` ids) metric by metric: `bench_compare`.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

use bench::kpi;
use bench::results::{Baseline, GATED, named_regressions};
use bench::run::{RunOptions, RunOutput, run};
use bench::suite::Suite;
use clap::{Arg, ArgAction, Command};

pub const BENCH_USAGE: &str = "usage: cli bench run [--suite smoke|full | --suite-file FILE] [--json] [--out DIR] [--baseline FILE] [--waive M,M] [--record FILE] [--history DIR --history-kind weekly|release] [--engines N] [--nodes N] [--keep-db]\n       cli bench compare A B [--json] [--force] [--history-ref REF]";

use crate::run_record::Provenance;
pub use crate::run_record::{
    HISTORY_SCHEMA, RUN_SCHEMA, RunRecord, append_record, record, seeds_digest, write_record,
};

/// The run's provenance: the build's manifest, the commit and tree state of the checkout the
/// build came from, the machine, the Stockfish build and the input files' checksums.
async fn provenance(
    args: &BenchArgs,
    stockfish: &str,
    env: &dyn Fn(&str) -> Option<String>,
) -> Provenance {
    let (commit, clean_tree) = {
        let mut own = crate::run_record::own_outputs(&args.out);
        own.extend(args.record.clone());
        crate::run_record::git_state(&algo::repo_root(), env("GITHUB_SHA"), &own)
    };
    let mut files = BTreeMap::new();
    for (name, path) in [
        ("suite_file", &args.suite_file),
        ("baseline", &args.baseline),
    ] {
        if let Some(sum) = path.as_deref().and_then(crate::run_record::file_sha256) {
            files.insert(name.to_owned(), sum);
        }
    }
    Provenance {
        algorithm_id: common::algorithm::id().to_owned(),
        manifest: serde_json::from_str(common::algorithm::manifest())
            .unwrap_or(serde_json::Value::Null),
        commit,
        clean_tree,
        machine: crate::run_record::machine(),
        stockfish: crate::run_record::stockfish(Path::new(stockfish)).await,
        files,
    }
}

/// Whether two runs drew the same players on the same seeds (so a comparison can pair them).
pub fn same_players(a: &Suite, b: &Suite) -> bool {
    fn key(s: &Suite) -> Vec<&bench::suite::PlayerDef> {
        let mut v: Vec<&bench::suite::PlayerDef> = s.players.iter().collect();
        v.sort_by(|x, y| x.name.cmp(&y.name));
        v
    }
    key(a) == key(b) && a.checkpoints == b.checkpoints
}

/// The comparison of two `bench-results.json` runs, B minus A.
pub fn compare_runs(a: &RunOutput, b: &RunOutput) -> kpi::Comparison {
    let paired = same_players(&a.suite, &b.suite);
    kpi::compare(
        &bench::results::units(&a.players),
        &bench::results::units(&b.players),
        paired,
        kpi::BOOTSTRAP,
        kpi::SEED,
    )
}

/// `cli bench compare A B [--json] [--force] [--history-ref REF]` (`bench_compare`). Exit codes: 0
/// done, 1 usage, input error or refused, 2 a guarded KPI clearly worse in B.
pub fn run_compare(argv: &[String], print: &dyn Fn(&str), print_error: &dyn Fn(&str)) -> i32 {
    crate::bench_compare::run(argv, &crate::bench_compare::git_show, print, print_error)
}

fn command() -> Command {
    Command::new("cli")
        .no_binary_name(true)
        .disable_help_flag(true)
        .disable_version_flag(true)
        .disable_help_subcommand(true)
        .arg(Arg::new("pos").num_args(0..))
        .arg(Arg::new("suite").long("suite"))
        .arg(Arg::new("suite-file").long("suite-file"))
        .arg(Arg::new("json").long("json").action(ArgAction::SetTrue))
        .arg(Arg::new("out").long("out"))
        .arg(Arg::new("baseline").long("baseline"))
        .arg(Arg::new("waive").long("waive"))
        .arg(Arg::new("record").long("record"))
        .arg(Arg::new("history").long("history"))
        .arg(Arg::new("history-kind").long("history-kind"))
        .arg(Arg::new("engines").long("engines"))
        .arg(Arg::new("nodes").long("nodes"))
        .arg(
            Arg::new("keep-db")
                .long("keep-db")
                .action(ArgAction::SetTrue),
        )
}

#[derive(Debug, PartialEq)]
pub struct BenchArgs {
    pub suite: String,
    /// A suite read from this JSON file instead of the named `suite`.
    pub suite_file: Option<PathBuf>,
    pub json: bool,
    pub out: PathBuf,
    pub baseline: Option<PathBuf>,
    /// Gated metrics whose regressions only warn (names from `bench::results::GATED`).
    pub waive: Vec<String>,
    /// Append the run's KPIs to this bench history (`bench-history-v1`).
    pub record: Option<PathBuf>,
    /// Write the record under this directory at its `bench-history` path (`runs/<...>.json`),
    /// named for the kind of run (`--history-kind weekly|release`).
    pub history: Option<(PathBuf, crate::run_record::RunKind)>,
    pub engines: usize,
    pub nodes: Option<u64>,
    pub keep_db: bool,
}

fn positive<T: std::str::FromStr + PartialOrd + Default>(
    v: Option<&String>,
    name: &str,
) -> Result<Option<T>, String> {
    match v {
        None => Ok(None),
        Some(s) => match s.trim().parse::<T>() {
            Ok(n) if n > T::default() => Ok(Some(n)),
            _ => Err(format!(
                "--{name} must be a positive integer\n{BENCH_USAGE}"
            )),
        },
    }
}

pub fn parse(argv: &[String]) -> Result<BenchArgs, String> {
    let m = command()
        .try_get_matches_from(argv)
        .map_err(|e| format!("{}\n{BENCH_USAGE}", e.render().to_string().trim_end()))?;
    let pos: Vec<&str> = m
        .get_many::<String>("pos")
        .map(|p| p.map(String::as_str).collect())
        .unwrap_or_default();
    if pos != ["bench", "run"] {
        return Err(BENCH_USAGE.to_owned());
    }
    let suite = m
        .get_one::<String>("suite")
        .map_or("smoke", String::as_str)
        .to_owned();
    if bench::suite::by_name(&suite).is_none() {
        return Err(format!("--suite must be smoke or full\n{BENCH_USAGE}"));
    }
    let suite_file = m.get_one::<String>("suite-file").map(PathBuf::from);
    if suite_file.is_some() && m.get_one::<String>("suite").is_some() {
        return Err(format!(
            "--suite and --suite-file cannot be used together\n{BENCH_USAGE}"
        ));
    }
    let waive: Vec<String> = m
        .get_one::<String>("waive")
        .map(|w| {
            w.split(',')
                .map(str::trim)
                .filter(|x| !x.is_empty())
                .map(str::to_owned)
                .collect()
        })
        .unwrap_or_default();
    if let Some(bad) = waive.iter().find(|w| !GATED.contains(&w.as_str())) {
        return Err(format!(
            "--waive: {bad} is not a gated metric ({})
{BENCH_USAGE}",
            GATED.join(", ")
        ));
    }
    let history = match (
        m.get_one::<String>("history"),
        m.get_one::<String>("history-kind"),
    ) {
        (None, None) => None,
        (Some(dir), Some(kind)) => match crate::run_record::RunKind::parse(kind) {
            Some(k) => Some((PathBuf::from(dir), k)),
            None => {
                return Err(format!(
                    "--history-kind must be weekly or release
{BENCH_USAGE}"
                ));
            }
        },
        _ => {
            return Err(format!(
                "--history and --history-kind go together
{BENCH_USAGE}"
            ));
        }
    };
    Ok(BenchArgs {
        suite,
        suite_file,
        json: m.get_flag("json"),
        out: PathBuf::from(m.get_one::<String>("out").map_or(".", String::as_str)),
        baseline: m.get_one::<String>("baseline").map(PathBuf::from),
        waive,
        record: m.get_one::<String>("record").map(PathBuf::from),
        history,
        engines: positive(m.get_one::<String>("engines"), "engines")?.unwrap_or(4),
        nodes: positive(m.get_one::<String>("nodes"), "nodes")?,
        keep_db: m.get_flag("keep-db"),
    })
}

/// Runs the benchmark. Exit codes: 0 done (thresholds are reported, not enforced), 1 usage or
/// run error, 2 a regression against `--baseline`.
pub async fn run_bench(
    argv: &[String],
    env: &dyn Fn(&str) -> Option<String>,
    print: &dyn Fn(&str),
    print_error: &dyn Fn(&str),
) -> i32 {
    if argv.get(1).map(String::as_str) == Some("compare") {
        return run_compare(argv, print, print_error);
    }
    let args = match parse(argv) {
        Ok(a) => a,
        Err(m) => {
            print_error(&m);
            return 1;
        }
    };
    let (Some(database_url), Some(stockfish)) = (env("DATABASE_URL"), env("STOCKFISH_PATH")) else {
        print_error("DATABASE_URL and STOCKFISH_PATH must be set");
        return 1;
    };
    let baseline: Option<Baseline> = match &args.baseline {
        None => None,
        Some(p) => match std::fs::read_to_string(p)
            .map_err(|e| e.to_string())
            .and_then(|s| serde_json::from_str(&s).map_err(|e| e.to_string()))
        {
            Ok(b) => Some(b),
            Err(e) => {
                print_error(&format!("reading {}: {e}", p.display()));
                return 1;
            }
        },
    };
    let suite = match &args.suite_file {
        None => bench::suite::by_name(&args.suite),
        Some(p) => match std::fs::read_to_string(p)
            .map_err(anyhow::Error::from)
            .and_then(|s| bench::suite::from_json(&s))
        {
            Ok(s) => Some(s),
            Err(e) => {
                print_error(&format!("reading {}: {e:#}", p.display()));
                return 1;
            }
        },
    };
    let Some(mut suite) = suite else {
        return 1;
    };
    if let Some(n) = args.nodes {
        suite.nodes = n;
    }
    // `ALGO_VARIANT=<name>` runs that variant side by side, on the same games (EXP-0006).
    let variant = match bench::variant_from_env(env("ALGO_VARIANT")) {
        Ok(v) => v,
        Err(e) => {
            print_error(&format!("ALGO_VARIANT: {e}"));
            return 1;
        }
    };
    if let Some((name, _)) = &variant {
        eprintln!("bench: algorithm variant {name} side by side");
    }
    // Read before the run, so its own output cannot make the tree look changed (ADR 0119
    // Amendment 1).
    let provenance = provenance(&args, &stockfish, env).await;
    let opts = RunOptions {
        database_url,
        stockfish: PathBuf::from(stockfish),
        engines: args.engines,
        out_dir: args.out.clone(),
        keep_db: args.keep_db,
        variant,
    };
    let out = match run(&suite, &opts, Box::new(|l| eprintln!("bench: {l}"))).await {
        Ok(o) => o,
        Err(e) => {
            print_error(&format!("bench: {e:#}"));
            return 1;
        }
    };
    if args.json {
        match serde_json::to_string_pretty(&out) {
            Ok(j) => print(&j),
            Err(e) => {
                print_error(&e.to_string());
                return 1;
            }
        }
    } else {
        print(&bench::results::markdown(&out.scorecard));
    }
    eprintln!(
        "bench: {:.0}s, {} engine searches, {} served from memory; wrote {}",
        out.seconds,
        out.engine_searches,
        out.memo_hits,
        args.out.display()
    );
    let rec = record(
        &out,
        &provenance,
        time::OffsetDateTime::now_utc().date(),
        args.engines,
    );
    if let Err(e) = write_record(&args.out, &rec) {
        print_error(&format!("bench: writing the run record: {e}"));
        return 1;
    }
    if let Some(path) = &args.record {
        if let Err(e) = append_record(path, &rec) {
            print_error(&format!("bench: recording the run: {e}"));
            return 1;
        }
        eprintln!("bench: recorded the run in {}", path.display());
    }
    if let Some((dir, kind)) = &args.history {
        match crate::run_record::write_history(dir, &rec, *kind) {
            Ok(p) => eprintln!("bench: wrote the history record {}", p.display()),
            Err(e) => {
                print_error(&format!("bench: writing the history record: {e}"));
                return 1;
            }
        }
    }
    if let Some(b) = baseline {
        let (waived, failing) =
            split_waived(named_regressions(&b, &out.scorecard.metrics), &args.waive);
        for r in &waived {
            // A GitHub annotation; plain text anywhere else.
            println!(
                "::warning title=bench (waived)::{}: {} (waived in docs/ci/gates.json, so it does not fail)",
                r.metric, r.message
            );
        }
        if !failing.is_empty() {
            for r in &failing {
                print_error(&format!("regression: {}", r.message));
            }
            return 2;
        }
        eprintln!("bench: no regression against the baseline");
    }
    0
}

/// Splits regressions into (waived, failing) by metric name.
pub fn split_waived(
    all: Vec<bench::results::Regression>,
    waive: &[String],
) -> (
    Vec<bench::results::Regression>,
    Vec<bench::results::Regression>,
) {
    all.into_iter()
        .partition(|r| waive.iter().any(|w| w == r.metric))
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;

    fn argv(s: &str) -> Vec<String> {
        s.split_whitespace().map(str::to_owned).collect()
    }

    #[test]
    fn parses_defaults_and_flags() {
        let a = parse(&argv("bench run")).unwrap();
        assert_eq!(a.suite, "smoke");
        assert_eq!(a.engines, 4);
        assert!(!a.json);
        let a = parse(&argv(
            "bench run --suite full --json --out /tmp/x --baseline b.json --engines 2 --nodes 5000",
        ))
        .unwrap();
        assert_eq!(a.suite, "full");
        assert!(a.json);
        assert_eq!(a.out, PathBuf::from("/tmp/x"));
        assert_eq!(a.baseline, Some(PathBuf::from("b.json")));
        assert!(a.waive.is_empty());
        assert_eq!((a.engines, a.nodes), (2, Some(5000)));
        let r = parse(&argv("bench run --suite full --record /tmp/h.json")).unwrap();
        assert_eq!(r.record, Some(PathBuf::from("/tmp/h.json")));
        assert_eq!(r.history, None);
        let h = parse(&argv(
            "bench run --suite full --history /tmp/hist --history-kind release",
        ))
        .unwrap();
        assert_eq!(
            h.history,
            Some((
                PathBuf::from("/tmp/hist"),
                crate::run_record::RunKind::Release
            ))
        );
        // The kind is required with --history, and only with it.
        assert!(parse(&argv("bench run --history /tmp/hist")).is_err());
        assert!(parse(&argv("bench run --history-kind weekly")).is_err());
        assert!(parse(&argv("bench run --history /tmp/h --history-kind nightly")).is_err());
    }

    #[test]
    fn waive_takes_only_gated_metrics() {
        let a = parse(&argv("bench run --waive top2_agreement,top1_precision")).unwrap();
        assert_eq!(a.waive, ["top2_agreement", "top1_precision"]);
        // EXP-0033 took coverage out of the gate, so there is nothing to waive.
        let e = parse(&argv("bench run --waive coverage")).unwrap_err();
        assert!(e.contains("coverage is not a gated metric"), "{e}");
        assert!(parse(&argv("bench run --waive")).is_err());
        let e = parse(&argv("bench run --waive covrage")).unwrap_err();
        assert!(e.contains("covrage is not a gated metric"), "{e}");
    }

    #[test]
    fn a_waived_regression_does_not_fail() {
        let r = |m: &'static str| bench::results::Regression {
            metric: m,
            message: format!("{m} moved"),
        };
        let (waived, failing) = split_waived(
            vec![r("top1_precision"), r("recall_at_2")],
            &["top1_precision".to_owned()],
        );
        assert_eq!(waived, [r("top1_precision")]);
        assert_eq!(failing, [r("recall_at_2")]);
        let (waived, failing) = split_waived(vec![r("top1_precision")], &[]);
        assert!(waived.is_empty());
        assert_eq!(failing, [r("top1_precision")]);
    }

    #[test]
    fn rejects_bad_input() {
        assert!(parse(&argv("bench")).is_err());
        assert!(
            parse(&argv("bench run --suite huge"))
                .unwrap_err()
                .contains("smoke or full")
        );
        assert!(parse(&argv("bench run --engines 0")).is_err());
        assert!(
            parse(&argv("bench run --suite smoke --suite-file s.json"))
                .unwrap_err()
                .contains("together")
        );
    }

    #[test]
    fn parses_a_suite_file() {
        let a = parse(&argv("bench run --suite-file /tmp/s.json --json")).unwrap();
        assert_eq!(a.suite_file, Some(PathBuf::from("/tmp/s.json")));
        assert_eq!(a.suite, "smoke");
    }

    use bench::flaws::{Tally, Unit as FlawUnit};
    use bench::results::{Checkpoint, FlawInfo, GenStats, PlayerResult, RankedItem, score};

    fn player(name: &str, flaw: Option<&str>, rank: Option<u32>) -> PlayerResult {
        let cp = |games| Checkpoint {
            games,
            ranked: rank
                .map(|r| {
                    vec![RankedItem {
                        key: "W1".to_owned(),
                        rank: r,
                        priority: 1.0,
                        confidence: 0.9,
                        posterior_rate: 0.1,
                        interval_low: 0.05,
                        interval_high: 0.15,
                        band_median: 0.01,
                        events: 5,
                        opportunities: 50,
                        drills: vec!["safe_unsafe".to_owned()],
                    }]
                })
                .unwrap_or_default(),
            estimates: vec![],
            benchmark_players: Some(12),
        };
        PlayerResult {
            name: name.to_owned(),
            flaw: flaw.map(|id| FlawInfo {
                id: id.to_owned(),
                rate: 0.05,
                target_key: "W1".to_owned(),
                unit: FlawUnit::Move,
                expected_drills: vec!["safe_unsafe".to_owned()],
            }),
            tally: Tally::default(),
            generation: GenStats::default(),
            checkpoints: vec![cp(30), cp(80)],
            perturbed: Some(cp(80)),
            deterministic: true,
            variant: None,
        }
    }

    pub(crate) fn output(ranks: [Option<u32>; 4]) -> RunOutput {
        let mut suite = bench::suite::smoke();
        suite.players.truncate(4);
        let players: Vec<PlayerResult> = suite
            .players
            .iter()
            .zip(ranks)
            .map(|(p, r)| player(&p.name, p.flaw.as_ref().map(|f| f.0.as_str()), r))
            .collect();
        RunOutput {
            scorecard: score(&suite.name, suite.nodes, &players),
            suite,
            engine_searches: 0,
            memo_hits: 0,
            seconds: 1.0,
            players,
            variant: None,
            stages: ["database", "engines", "players", "score", "teardown"]
                .into_iter()
                .map(|name| bench::run::Stage {
                    name: name.to_owned(),
                    seconds: 0.5,
                })
                .collect(),
        }
    }

    #[test]
    fn a_record_appends_to_a_bench_history_the_site_reads() {
        let dir = std::env::temp_dir().join(format!("bench-history-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let path = dir.join("history.json");
        let _ = std::fs::remove_file(&path);
        let out = output([Some(1), Some(1), None, Some(2)]);
        let date = time::Date::from_calendar_date(2026, time::Month::November, 28).unwrap();
        let rec = record(&out, &crate::run_record::tests::provenance(), date, 4);
        assert_eq!(rec.date, "2026-11-28");
        assert_eq!(rec.tier, "synthetic");
        assert!(rec.seeds.starts_with("smoke:"));
        append_record(&path, &rec).unwrap();
        append_record(&path, &rec).unwrap();
        let h: serde_json::Value =
            serde_json::from_str(&std::fs::read_to_string(&path).unwrap()).unwrap();
        assert_eq!(h["schema"], HISTORY_SCHEMA);
        let runs = h["runs"].as_array().unwrap();
        assert_eq!(runs.len(), 2);
        assert_eq!(runs[0]["schema"], RUN_SCHEMA);
        let m = &runs[0]["metrics"];
        for name in [
            "recall_at_2",
            "recall_at_2_macro",
            "km_median_games",
            "top2_jaccard",
            "clean_false_weakness",
            "flaw_types_detectable",
            "deterministic",
        ] {
            assert!(m.get(name).is_some(), "{name} missing from {m}");
            assert!(m[name].get("level").is_some(), "{name} has no level");
            assert!(m[name].get("n").is_some(), "{name} has no n");
        }
        assert_eq!(m["deterministic"]["level"], "exact");
        // The record round-trips.
        let back: RunRecord = serde_json::from_value(runs[1].clone()).unwrap();
        assert_eq!(back, rec);
        // A file that is not a history is refused, not overwritten.
        std::fs::write(&path, "{\"schema\": \"other\"}").unwrap();
        assert!(append_record(&path, &rec).is_err());
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn compare_pairs_runs_on_the_same_seeds_and_reads_the_interval() {
        let a = output([Some(1), Some(1), None, None]);
        let b = output([Some(1), Some(1), Some(1), None]);
        // Through JSON, as `cli bench compare` reads bench-results.json.
        let a: RunOutput = serde_json::from_str(&serde_json::to_string(&a).unwrap()).unwrap();
        let c = compare_runs(&a, &b);
        assert!(c.paired);
        let same = compare_runs(&a, &a);
        let r = same
            .metrics
            .iter()
            .find(|d| d.name == "recall_at_2")
            .unwrap();
        assert_eq!(r.verdict, "no clear difference");
        let r = c.metrics.iter().find(|d| d.name == "recall_at_2").unwrap();
        assert!(r.difference.unwrap() > 0.0);
        let mut other = b.clone();
        other.suite.players[0].seed += 1;
        assert!(!compare_runs(&a, &other).paired);
        let printed = std::cell::RefCell::new(String::new());
        let dir = std::env::temp_dir().join(format!("bench-compare-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let (pa, pb) = (dir.join("a.json"), dir.join("b.json"));
        std::fs::write(&pa, serde_json::to_string(&a).unwrap()).unwrap();
        std::fs::write(&pb, serde_json::to_string(&b).unwrap()).unwrap();
        let args = vec![
            "bench".to_owned(),
            "compare".to_owned(),
            pa.display().to_string(),
            pb.display().to_string(),
            "--json".to_owned(),
        ];
        let code = run_compare(&args, &|l| printed.borrow_mut().push_str(l), &|_| {});
        assert_eq!(code, 0);
        let j: serde_json::Value = serde_json::from_str(&printed.borrow()).unwrap();
        assert_eq!(j["schema"], "bench-compare-v2");
        assert_eq!(j["comparison"]["schema"], "bench-compare-v1");
        assert_eq!(j["comparison"]["paired"], true);
        assert_eq!(
            run_compare(&argv("bench compare only-one.json"), &|_| {}, &|_| {}),
            1
        );
        std::fs::remove_dir_all(&dir).unwrap();
    }
}
