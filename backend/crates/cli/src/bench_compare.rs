//! `cli bench compare A B [--json] [--force] [--history-ref REF]` (#58, ADR 0119 Amendment 2):
//! two benchmark runs, metric by metric, B minus A.
//!
//! A and B are each a file (a `run-record-v1`, such as `run-record.json` or a record of the
//! `bench-history` branch, or a `bench-results.json`) or the id of a record on the branch
//! (`2026-12-07-full-algo-7.0.0+0123456789ab-weekly`, or its `runs/<id>.json` path), read with
//! `git show REF:runs/<id>.json` (default REF `origin/bench-history`).
//!
//! The numbers are `bench::kpi::compare`'s: an 80% bootstrap interval of B minus A over the
//! players (stratified by flaw type, 2,000 resamples, seed 119), paired by player when both runs
//! drew the same suite; the verdict is read from the interval alone. Nothing here is a new rule.
//!
//! Before comparing, the two runs' provenance is checked. A different suite, seeds, node count
//! or suite checksum means different players, so the comparison is refused (exit 1) unless
//! `--force`; a different machine, Stockfish build, engine count or other input checksum, a
//! changed tree or a missing provenance is printed as a warning.
//!
//! Exit codes: 0 no guarded KPI clearly worse; 1 usage, input error or refused; 2 a guarded KPI
//! (one standing for a gated metric of `bench::results::GATED`) is clearly worse: its whole
//! interval lies on the worse side, or `deterministic` went from yes to no.

use std::path::Path;

use bench::kpi::{self, Comparison, Difference, Unit};
use bench::run::RunOutput;
use serde::Serialize;

use crate::run_record::{RUN_SCHEMA, RunRecord, seeds_digest, suite_checksum};

/// The compare's JSON schema (`bench::kpi::Comparison` is its `comparison`).
pub const COMPARE_SCHEMA: &str = "bench-compare-v2";
/// Where record ids are read from.
pub const DEFAULT_HISTORY_REF: &str = "origin/bench-history";
pub const COMPARE_USAGE: &str = "usage: cli bench compare A B [--json] [--force] [--history-ref REF]\n  A, B: a run-record.json, a bench-results.json, or a bench-history id (runs/<date>-<suite>-<algorithm_id>-<kind>.json)";

/// The KPIs that stand for the bench's gated metrics (`bench::results::GATED`, ADR 0121): KPI
/// name, gated name. `top1_precision` has no KPI, so the compare does not guard it.
pub const GUARDED: [(&str, &str); 6] = [
    ("recall_at_2", "recall_at_2"),
    ("plan_hit_rate", "plan_hit_rate"),
    ("top2_jaccard", "top2_agreement"),
    ("coverage", "coverage"),
    ("clean_false_weakness", "clean_false_alarms"),
    ("deterministic", "deterministic"),
];

/// One side of a comparison, read from a record or a `bench-results.json`.
#[derive(Clone, Debug)]
pub struct Side {
    pub label: String,
    pub suite: String,
    /// `run_record::seeds_digest`.
    pub seeds: String,
    pub nodes: u64,
    /// The sha256 of the suite's canonical JSON.
    pub suite_checksum: Option<String>,
    pub units: Vec<Unit>,
    pub deterministic: Option<bool>,
    /// The record, with its provenance; `None` for a `bench-results.json`.
    pub record: Option<RunRecord>,
}

/// A side from a file's text: a `run-record-v1` when its `schema` says so, else a
/// `bench-results.json`.
pub fn side_from_json(label: &str, text: &str) -> Result<Side, String> {
    let v: serde_json::Value =
        serde_json::from_str(text).map_err(|e| format!("reading {label}: {e}"))?;
    if v.get("schema").and_then(|s| s.as_str()) == Some(RUN_SCHEMA) {
        let rec: RunRecord =
            serde_json::from_value(v).map_err(|e| format!("reading {label}: {e}"))?;
        let Some(units) = rec.units.clone() else {
            return Err(format!(
                "{label}: the record has no units (written before ADR 0119 Amendment 2), so its players cannot be resampled; compare its bench-results.json"
            ));
        };
        return Ok(Side {
            label: label.to_owned(),
            suite: rec.suite.clone(),
            seeds: rec.seeds.clone(),
            nodes: rec.nodes,
            suite_checksum: rec
                .inputs
                .as_ref()
                .and_then(|i| i.checksums.get("suite").cloned()),
            units,
            deterministic: rec
                .metrics
                .get("deterministic")
                .and_then(|k| k.value)
                .map(|x| x == 1.0),
            record: Some(rec),
        });
    }
    let out: RunOutput = serde_json::from_value(v).map_err(|e| format!("reading {label}: {e}"))?;
    Ok(Side {
        label: label.to_owned(),
        suite: out.suite.name.clone(),
        seeds: seeds_digest(&out.suite),
        nodes: out.suite.nodes,
        suite_checksum: Some(suite_checksum(&out.suite)),
        units: bench::results::units(&out.players),
        deterministic: Some(out.scorecard.metrics.deterministic),
        record: None,
    })
}

/// What makes a comparison unfair (`refused`) or worth a caveat (`warnings`).
#[derive(Clone, Debug, Default, PartialEq, Serialize)]
pub struct Fairness {
    pub refused: Vec<String>,
    pub warnings: Vec<String>,
}

fn opt<T: std::fmt::Debug>(x: &Option<T>) -> String {
    x.as_ref()
        .map_or("unknown".to_owned(), |v| format!("{v:?}"))
}

/// Checks that A and B ran the same players the same way.
pub fn fairness(a: &Side, b: &Side) -> Fairness {
    let mut f = Fairness::default();
    if a.suite != b.suite {
        f.refused
            .push(format!("suite: A ran {}, B ran {}", a.suite, b.suite));
    }
    if a.seeds != b.seeds {
        f.refused.push(format!(
            "seeds: A drew {}, B drew {} (other players or seeds)",
            a.seeds, b.seeds
        ));
    }
    if a.nodes != b.nodes {
        f.refused.push(format!(
            "nodes: A searched {} nodes, B {}",
            a.nodes, b.nodes
        ));
    }
    if let (Some(x), Some(y)) = (&a.suite_checksum, &b.suite_checksum)
        && x != y
    {
        f.refused.push(format!(
            "suite checksum: A {x}, B {y} (the suite's players, flaws or checkpoints differ)"
        ));
    }
    match (&a.record, &b.record) {
        (Some(ra), Some(rb)) => provenance_warnings(ra, rb, &mut f.warnings),
        _ => {
            for s in [a, b] {
                if s.record.is_none() {
                    f.warnings.push(format!(
                        "{} is a bench-results.json, with no provenance: machine, Stockfish and tree not checked",
                        s.label
                    ));
                }
            }
        }
    }
    f
}

fn provenance_warnings(a: &RunRecord, b: &RunRecord, out: &mut Vec<String>) {
    for (name, r) in [("A", a), ("B", b)] {
        match r.clean_tree {
            Some(true) => {}
            Some(false) => out.push(format!(
                "{name} ran from a tree with uncommitted changes: its commit does not say what ran"
            )),
            None => out.push(format!("{name}: whether its tree was clean is unknown")),
        }
        if r.machine.is_none() || r.stockfish.is_none() || r.inputs.is_none() {
            out.push(format!(
                "{name} was written before ADR 0119 Amendment 1: its machine, Stockfish or inputs are not recorded"
            ));
        }
    }
    if let (Some(x), Some(y)) = (&a.machine, &b.machine) {
        let mut diff = Vec::new();
        if x.cpu_model != y.cpu_model {
            diff.push(format!(
                "cpu {} vs {}",
                opt(&x.cpu_model),
                opt(&y.cpu_model)
            ));
        }
        if x.cores != y.cores {
            diff.push(format!("cores {} vs {}", opt(&x.cores), opt(&y.cores)));
        }
        if x.ram_bytes != y.ram_bytes {
            diff.push(format!(
                "ram {} vs {}",
                opt(&x.ram_bytes),
                opt(&y.ram_bytes)
            ));
        }
        if x.os != y.os {
            diff.push(format!("os {:?} vs {:?}", x.os, y.os));
        }
        if x.arch != y.arch {
            diff.push(format!("arch {} vs {}", x.arch, y.arch));
        }
        if !diff.is_empty() {
            out.push(format!(
                "machine differs ({}): the searches are node-limited, but the stage timings are not comparable",
                diff.join("; ")
            ));
        }
    }
    if let (Some(x), Some(y)) = (&a.stockfish, &b.stockfish)
        && (x.sha256 != y.sha256 || x.banner != y.banner)
    {
        out.push(format!(
            "Stockfish differs (A {} {}, B {} {}): a difference may come from the engine, not the algorithm",
            opt(&x.banner),
            opt(&x.sha256),
            opt(&y.banner),
            opt(&y.sha256)
        ));
    }
    if a.engines != b.engines {
        out.push(format!(
            "engines: A ran {}, B {}: the stage timings are not comparable",
            a.engines, b.engines
        ));
    }
    if let (Some(x), Some(y)) = (&a.inputs, &b.inputs) {
        let names: std::collections::BTreeSet<&String> = x
            .checksums
            .keys()
            .chain(y.checksums.keys())
            .filter(|k| k.as_str() != "suite")
            .collect();
        for n in names {
            let (cx, cy) = (x.checksums.get(n), y.checksums.get(n));
            if cx != cy {
                out.push(format!(
                    "input {n} differs: A {}, B {}",
                    cx.map_or("absent", String::as_str),
                    cy.map_or("absent", String::as_str)
                ));
            }
        }
    }
}

/// A guarded KPI clearly worse in B.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct GuardedRegression {
    pub kpi: String,
    /// Its name in `bench::results::GATED`.
    pub gated: String,
    pub message: String,
}

/// Whether coverage moved further from 0.8 from A to B, read by the bench's own rule
/// (`bench::results::named_regressions`, |B − 0.8| against |A − 0.8|) with no tolerance: the
/// interval has already said the move is clear.
pub fn coverage_further(a: f64, b: f64) -> bool {
    use bench::results::{Baseline, Metrics, Tolerance, named_regressions};
    let metrics = |coverage: f64| Metrics {
        recall_at_2: 0.0,
        recall_at_1: 0.0,
        top1_precision: None,
        clean_top1_false_alarms: 0,
        clean_players: 0,
        coverage: Some(coverage),
        coverage_samples: 0,
        plan_hit_rate: 0.0,
        mean_games_to_detection: None,
        deterministic: true,
        top2_agreement: None,
    };
    let base = Baseline {
        suite: String::new(),
        metrics: metrics(a),
        tolerance: Tolerance {
            recall_at_2: 0.0,
            top1_precision: 0.0,
            plan_hit_rate: 0.0,
            coverage: 0.0,
            top2_agreement: 0.0,
        },
        known_gaps: Vec::new(),
    };
    named_regressions(&base, &metrics(b))
        .iter()
        .any(|r| r.metric == "coverage")
}

/// Whether the difference's interval lies wholly on the worse side, by `kpi::better`. For
/// coverage (better closer to 0.8) a clear move is worse when B is further from 0.8 than A
/// ([`coverage_further`]).
pub fn clearly_worse(d: &Difference) -> bool {
    let clear = d.verdict == "higher" || d.verdict == "lower";
    match d.better.as_str() {
        "higher" => d.verdict == "lower",
        "lower" => d.verdict == "higher",
        _ => clear && matches!((d.a, d.b), (Some(a), Some(b)) if coverage_further(a, b)),
    }
}

/// The guarded KPIs clearly worse in B, in [`GUARDED`] order.
pub fn guarded_regressions(c: &Comparison, a: &Side, b: &Side) -> Vec<GuardedRegression> {
    let mut out = Vec::new();
    for (name, gated) in GUARDED {
        if name == "deterministic" {
            if a.deterministic == Some(true) && b.deterministic == Some(false) {
                out.push(GuardedRegression {
                    kpi: name.to_owned(),
                    gated: gated.to_owned(),
                    message: "deterministic: A gave the same weaknesses from the same data, B does not (exact)".to_owned(),
                });
            }
            continue;
        }
        let Some(d) = c.metrics.iter().find(|d| d.name == name) else {
            continue;
        };
        if clearly_worse(d) {
            let [lo, hi] = d.interval.unwrap_or([f64::NAN, f64::NAN]);
            out.push(GuardedRegression {
                kpi: name.to_owned(),
                gated: gated.to_owned(),
                message: format!(
                    "{name}: {} to {}, B − A {:+.3} with 80% interval [{lo:+.3}, {hi:+.3}], wholly on the worse side (better is {})",
                    d.a.map_or("–".to_owned(), |x| format!("{x:.3}")),
                    d.b.map_or("–".to_owned(), |x| format!("{x:.3}")),
                    d.difference.unwrap_or(f64::NAN),
                    d.better
                ),
            });
        }
    }
    out
}

/// The whole comparison, as `--json` prints it.
#[derive(Clone, Debug, PartialEq, Serialize)]
pub struct Report {
    pub schema: String,
    pub a: String,
    pub b: String,
    pub fairness: Fairness,
    /// `--force` compared runs whose comparison was refused.
    pub forced: bool,
    /// Absent when the comparison was refused.
    pub comparison: Option<Comparison>,
    pub regressions: Vec<GuardedRegression>,
}

impl Report {
    /// 1 refused, 2 a guarded KPI clearly worse, else 0.
    pub fn exit_code(&self) -> i32 {
        if self.comparison.is_none() {
            1
        } else if !self.regressions.is_empty() {
            2
        } else {
            0
        }
    }
}

/// Compares two sides: refused when unfair unless `force`.
pub fn compare(a: &Side, b: &Side, force: bool) -> Report {
    let fairness = fairness(a, b);
    let fair = fairness.refused.is_empty();
    let (comparison, regressions) = if fair || force {
        let paired = fair && a.suite_checksum.is_some() && a.suite_checksum == b.suite_checksum;
        let c = kpi::compare(&a.units, &b.units, paired, kpi::BOOTSTRAP, kpi::SEED);
        let r = guarded_regressions(&c, a, b);
        (Some(c), r)
    } else {
        (None, Vec::new())
    };
    Report {
        schema: COMPARE_SCHEMA.to_owned(),
        a: a.label.clone(),
        b: b.label.clone(),
        fairness,
        forced: force && !fair,
        comparison,
        regressions,
    }
}

/// The report as Markdown: the fairness checks, `kpi::compare_markdown`'s table, the guarded KPIs.
pub fn markdown(r: &Report) -> String {
    let mut out = String::new();
    match &r.comparison {
        Some(c) => out.push_str(&kpi::compare_markdown(c, &r.a, &r.b)),
        None => out.push_str(&format!(
            "# Benchmark comparison\n\nA: {}\nB: {}\n",
            r.a, r.b
        )),
    }
    out.push_str("\n## Fairness\n\n");
    if r.fairness.refused.is_empty() && r.fairness.warnings.is_empty() {
        out.push_str("Same suite, seeds and nodes; same machine, Stockfish and inputs.\n");
    }
    for x in &r.fairness.refused {
        let lead = if r.forced {
            "Not fair (forced)"
        } else {
            "Refused"
        };
        out.push_str(&format!("- {lead}: {x}\n"));
    }
    for x in &r.fairness.warnings {
        out.push_str(&format!("- Warning: {x}\n"));
    }
    if r.comparison.is_none() {
        out.push_str(
            "\nNot compared: the runs drew different players. `--force` compares them unpaired.\n",
        );
        return out;
    }
    out.push_str(&format!(
        "\n## Guarded KPIs\n\n{}: the KPIs of the bench's gated metrics. A clear regression is an 80% interval wholly on the worse side.\n\n",
        GUARDED.map(|g| g.0).join(", ")
    ));
    if r.regressions.is_empty() {
        out.push_str("No guarded KPI is clearly worse in B.\n");
    }
    for g in &r.regressions {
        out.push_str(&format!("- Regression: {}\n", g.message));
    }
    out
}

/// A history id from an argument: `<id>`, `<id>.json`, `runs/<id>` or `runs/<id>.json`, where an
/// id is ASCII letters, digits, `.`, `_`, `+` and `-` (what `run_record::history_path` writes).
pub fn history_id(arg: &str) -> Option<&str> {
    let s = arg.strip_prefix("runs/").unwrap_or(arg);
    let s = s.strip_suffix(".json").unwrap_or(s);
    let ok = !s.is_empty()
        && !s.starts_with('.')
        && s.chars()
            .all(|c| c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '+' | '-'));
    ok.then_some(s)
}

/// Reads one argument: a file when it exists, else a history id read through `git_show`
/// (`REF:runs/<id>.json`). Returns the label and the text.
pub fn resolve(
    arg: &str,
    history_ref: &str,
    git_show: &dyn Fn(&str) -> Result<String, String>,
) -> Result<(String, String), String> {
    let path = Path::new(arg);
    if path.is_file() {
        let text = std::fs::read_to_string(path).map_err(|e| format!("reading {arg}: {e}"))?;
        return Ok((arg.to_owned(), text));
    }
    let Some(id) = history_id(arg) else {
        return Err(format!("{arg}: no such file, nor a bench-history id"));
    };
    let spec = format!("{history_ref}:runs/{id}.json");
    let text = git_show(&spec).map_err(|e| format!("{arg}: neither a file nor {spec}: {e}"))?;
    Ok((format!("bench-history:runs/{id}.json"), text))
}

/// `git show SPEC` in the current directory.
pub fn git_show(spec: &str) -> Result<String, String> {
    let out = std::process::Command::new("git")
        .args(["-c", "safe.directory=*", "show", spec])
        .output()
        .map_err(|e| format!("git: {e}"))?;
    if out.status.success() {
        String::from_utf8(out.stdout).map_err(|e| e.to_string())
    } else {
        Err(String::from_utf8_lossy(&out.stderr).trim().to_owned())
    }
}

#[derive(Debug, PartialEq)]
pub struct CompareArgs {
    pub a: String,
    pub b: String,
    pub json: bool,
    pub force: bool,
    pub history_ref: String,
}

/// Parses `bench compare A B [--json] [--force] [--history-ref REF]`.
pub fn parse(argv: &[String]) -> Result<CompareArgs, String> {
    let mut pos = Vec::new();
    let (mut json, mut force, mut history_ref) = (false, false, DEFAULT_HISTORY_REF.to_owned());
    let mut it = argv.iter().skip(2);
    while let Some(x) = it.next() {
        match x.as_str() {
            "--json" => json = true,
            "--force" => force = true,
            "--history-ref" => match it.next() {
                Some(r) if !r.starts_with("--") => history_ref = r.clone(),
                _ => return Err(COMPARE_USAGE.to_owned()),
            },
            s if s.starts_with("--") => return Err(COMPARE_USAGE.to_owned()),
            _ => pos.push(x.clone()),
        }
    }
    let [a, b] = <[String; 2]>::try_from(pos).map_err(|_| COMPARE_USAGE.to_owned())?;
    Ok(CompareArgs {
        a,
        b,
        json,
        force,
        history_ref,
    })
}

/// Runs the compare with `git_show` for history ids. See the module's exit codes.
pub fn run(
    argv: &[String],
    git_show: &dyn Fn(&str) -> Result<String, String>,
    print: &dyn Fn(&str),
    print_error: &dyn Fn(&str),
) -> i32 {
    let args = match parse(argv) {
        Ok(a) => a,
        Err(e) => {
            print_error(&e);
            return 1;
        }
    };
    let side = |arg: &str| -> Result<Side, String> {
        let (label, text) = resolve(arg, &args.history_ref, git_show)?;
        side_from_json(&label, &text)
    };
    let (a, b) = match (side(&args.a), side(&args.b)) {
        (Ok(a), Ok(b)) => (a, b),
        (Err(e), _) | (_, Err(e)) => {
            print_error(&e);
            return 1;
        }
    };
    let report = compare(&a, &b, args.force);
    if args.json {
        match serde_json::to_string_pretty(&report) {
            Ok(j) => print(&j),
            Err(e) => {
                print_error(&e.to_string());
                return 1;
            }
        }
    } else {
        print(&markdown(&report));
    }
    for x in &report.fairness.refused {
        print_error(&format!("refused: {x}"));
    }
    for g in &report.regressions {
        print_error(&format!("regression: {}", g.message));
    }
    report.exit_code()
}

#[cfg(test)]
mod tests {
    use super::*;
    use serde_json::Value;

    fn fixture() -> Value {
        let path = algo::repo_root().join("bench/run-record.example.json");
        serde_json::from_str(&std::fs::read_to_string(path).unwrap()).unwrap()
    }

    fn unit(name: &str, flaw: Option<&str>, detected: Option<usize>) -> Unit {
        Unit {
            player: name.to_owned(),
            flaw: flaw.map(str::to_owned),
            hit2: detected.is_some(),
            detected_at: detected,
            last_games: 80,
            covered: vec![true, true, false, true],
            jaccard: Some(1.0),
            flagged: false,
            plan_hit: detected.is_some(),
        }
    }

    /// The committed fixture with 12 hang players, `found` of them detected at 30 games.
    fn record_with(found: usize) -> Value {
        let mut v = fixture();
        let mut units = vec![unit("clean-1", None, None)];
        for i in 0..12 {
            units.push(unit(
                &format!("hang-{i}"),
                Some("hang"),
                (i < found).then_some(30),
            ));
        }
        v["units"] = serde_json::to_value(units).unwrap();
        v
    }

    fn side(label: &str, v: &Value) -> Side {
        side_from_json(label, &v.to_string()).unwrap()
    }

    fn argv(s: &str) -> Vec<String> {
        s.split_whitespace().map(str::to_owned).collect()
    }

    #[test]
    fn the_same_record_twice_is_fair_with_no_difference_and_exit_0() {
        let a = side("a.json", &record_with(10));
        let r = compare(&a, &a.clone(), false);
        assert_eq!(r.fairness, Fairness::default());
        let c = r.comparison.as_ref().unwrap();
        assert!(c.paired);
        let d = c.metrics.iter().find(|d| d.name == "recall_at_2").unwrap();
        assert_eq!(
            (d.a, d.b, d.difference),
            (Some(10.0 / 12.0), Some(10.0 / 12.0), Some(0.0))
        );
        assert_eq!(d.verdict, "no clear difference");
        assert!(r.regressions.is_empty());
        assert_eq!(r.exit_code(), 0);
        let md = markdown(&r);
        assert!(
            md.contains("| recall_at_2 | 0.833 | 0.833 | +0.000 |"),
            "{md}"
        );
        assert!(md.contains("No guarded KPI is clearly worse in B."), "{md}");
        // Deterministic: the same inputs print the same bytes.
        assert_eq!(md, markdown(&compare(&a, &a.clone(), false)));
    }

    #[test]
    fn a_clear_fall_in_a_guarded_kpi_is_a_regression_and_exit_2() {
        let a = side("a.json", &record_with(12));
        let b = side("b.json", &record_with(4));
        let r = compare(&a, &b, false);
        let c = r.comparison.as_ref().unwrap();
        let d = c.metrics.iter().find(|d| d.name == "recall_at_2").unwrap();
        assert!((d.difference.unwrap() + 8.0 / 12.0).abs() < 1e-12);
        assert_eq!(d.verdict, "lower");
        assert!(clearly_worse(d));
        let kpis: Vec<&str> = r.regressions.iter().map(|g| g.kpi.as_str()).collect();
        assert_eq!(kpis, ["recall_at_2", "plan_hit_rate"]);
        assert_eq!(r.regressions[0].gated, "recall_at_2");
        assert_eq!(r.exit_code(), 2);
        // The other way round it is a gain, not a regression.
        let back = compare(&b, &a, false);
        assert!(back.regressions.is_empty());
        assert_eq!(back.exit_code(), 0);
        assert!(markdown(&r).contains("- Regression: recall_at_2: 1.000 to 0.333"));
    }

    #[test]
    fn a_determinism_loss_is_a_regression() {
        let a = side("a.json", &record_with(12));
        let mut bv = record_with(12);
        bv["metrics"]["deterministic"]["value"] = Value::from(0.0);
        let r = compare(&a, &side("b.json", &bv), false);
        assert_eq!(r.regressions.len(), 1);
        assert_eq!(r.regressions[0].gated, "deterministic");
        assert_eq!(r.exit_code(), 2);
    }

    #[test]
    fn a_mismatched_suite_is_refused_unless_forced() {
        let a = side("a.json", &record_with(12));
        let mut bv = record_with(12);
        bv["suite"] = Value::from("full");
        bv["seeds"] = Value::from("full:0123456789abcdef");
        bv["inputs"]["checksums"]["suite"] = Value::from("44".repeat(32));
        let b = side("b.json", &bv);
        let r = compare(&a, &b, false);
        assert_eq!(r.comparison, None);
        assert_eq!(r.exit_code(), 1);
        assert_eq!(r.fairness.refused.len(), 3, "{:?}", r.fairness.refused);
        assert!(r.fairness.refused[0].starts_with("suite: A ran smoke, B ran full"));
        let md = markdown(&r);
        assert!(
            md.contains("- Refused: suite: A ran smoke, B ran full"),
            "{md}"
        );
        // Forced: compared unpaired, still flagged as unfair.
        let f = compare(&a, &b, true);
        assert!(f.forced);
        assert!(!f.comparison.as_ref().unwrap().paired);
        assert!(markdown(&f).contains("- Not fair (forced): suite"));
        // A node count alone is refused too.
        let mut nv = record_with(12);
        nv["nodes"] = Value::from(2_000_000);
        assert_eq!(
            compare(&a, &side("n.json", &nv), false).fairness.refused,
            ["nodes: A searched 1000000 nodes, B 2000000"]
        );
    }

    #[test]
    fn a_different_machine_stockfish_or_tree_warns_but_compares() {
        let a = side("a.json", &record_with(12));
        let mut bv = record_with(12);
        bv["machine"]["cores"] = Value::from(8);
        bv["stockfish"]["sha256"] = Value::from("55".repeat(32));
        bv["clean_tree"] = Value::Bool(false);
        bv["inputs"]["checksums"]["baseline"] = Value::from("66".repeat(32));
        bv["engines"] = Value::from(8);
        let r = compare(&a, &side("b.json", &bv), false);
        assert!(r.fairness.refused.is_empty());
        let w = r.fairness.warnings.join("\n");
        for part in [
            "B ran from a tree with uncommitted changes",
            "machine differs (cores 4 vs 8)",
            "Stockfish differs",
            "engines: A ran 4, B 8",
            "input baseline differs",
        ] {
            assert!(w.contains(part), "{part} not in {w}");
        }
        assert_eq!(r.exit_code(), 0);
    }

    #[test]
    fn a_record_without_units_is_refused_with_a_reason() {
        let mut v = fixture();
        v.as_object_mut().unwrap().remove("units");
        let e = side_from_json("old.json", &v.to_string()).unwrap_err();
        assert!(e.contains("has no units"), "{e}");
    }

    #[test]
    fn history_ids_resolve_through_git_show_and_files_come_first() {
        assert_eq!(
            history_id("runs/2026-12-07-full-algo-7.0.0+0123456789ab.json"),
            Some("2026-12-07-full-algo-7.0.0+0123456789ab")
        );
        assert_eq!(history_id("2026-12-07-full-x"), Some("2026-12-07-full-x"));
        for bad in ["", "runs/../x", "a/b", ".hidden", "x y", "runs/"] {
            assert_eq!(history_id(bad), None, "{bad}");
        }
        let text = record_with(12).to_string();
        let seen = std::cell::RefCell::new(Vec::new());
        let show = |spec: &str| -> Result<String, String> {
            seen.borrow_mut().push(spec.to_owned());
            Ok(text.clone())
        };
        let (label, got) = resolve("2026-12-07-full-x", "origin/bench-history", &show).unwrap();
        assert_eq!(label, "bench-history:runs/2026-12-07-full-x.json");
        assert_eq!(got, text);
        assert_eq!(
            *seen.borrow(),
            ["origin/bench-history:runs/2026-12-07-full-x.json"]
        );
        let missing = |_: &str| -> Result<String, String> { Err("fatal: path not found".into()) };
        assert!(
            resolve("x", "r", &missing)
                .unwrap_err()
                .contains("neither a file nor r:runs/x.json")
        );
        assert!(
            resolve("a/b", "r", &missing)
                .unwrap_err()
                .contains("no such file")
        );
    }

    #[test]
    fn the_command_reads_files_and_ids_and_prints_json() {
        let dir = std::env::temp_dir().join(format!("bench-cmp-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let pa = dir.join("a.json");
        std::fs::write(&pa, record_with(12).to_string()).unwrap();
        let b = record_with(4).to_string();
        let show = |_: &str| -> Result<String, String> { Ok(b.clone()) };
        let printed = std::cell::RefCell::new(String::new());
        let errors = std::cell::RefCell::new(String::new());
        let args = argv(&format!(
            "bench compare {} 2026-12-07-smoke-algo-7.0.0+0123456789ab --json --history-ref bench-history",
            pa.display()
        ));
        let code = run(&args, &show, &|l| printed.borrow_mut().push_str(l), &|l| {
            errors.borrow_mut().push_str(l)
        });
        assert_eq!(code, 2);
        let j: Value = serde_json::from_str(&printed.borrow()).unwrap();
        assert_eq!(j["schema"], COMPARE_SCHEMA);
        assert_eq!(
            j["b"],
            "bench-history:runs/2026-12-07-smoke-algo-7.0.0+0123456789ab.json"
        );
        assert_eq!(j["comparison"]["schema"], "bench-compare-v1");
        assert_eq!(j["comparison"]["paired"], true);
        assert_eq!(j["regressions"][0]["kpi"], "recall_at_2");
        assert!(errors.borrow().contains("regression: recall_at_2"));
        assert_eq!(
            run(&argv("bench compare only-one"), &show, &|_| {}, &|_| {}),
            1
        );
        assert_eq!(
            parse(&argv("bench compare a b --force --history-ref r")).unwrap(),
            CompareArgs {
                a: "a".into(),
                b: "b".into(),
                json: false,
                force: true,
                history_ref: "r".into()
            }
        );
        assert!(parse(&argv("bench compare a b --history-ref")).is_err());
        assert!(parse(&argv("bench compare a b --nope")).is_err());
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn every_guarded_kpi_names_a_gated_metric() {
        for (kpi_name, gated) in GUARDED {
            assert!(bench::results::GATED.contains(&gated), "{gated}");
            if kpi_name != "deterministic" {
                assert!(kpi::values(&[]).contains_key(kpi_name), "{kpi_name}");
            }
        }
        let unguarded: Vec<&str> = bench::results::GATED
            .iter()
            .copied()
            .filter(|g| !GUARDED.iter().any(|x| x.1 == *g))
            .collect();
        assert_eq!(unguarded, ["top1_precision"]);
    }

    #[test]
    fn coverage_is_worse_moving_away_from_the_level() {
        let d = |a: f64, b: f64, verdict: &str| Difference {
            name: "coverage".into(),
            a: Some(a),
            b: Some(b),
            difference: Some(b - a),
            interval: None,
            level: 0.8,
            resamples: 0,
            verdict: verdict.into(),
            better: kpi::better("coverage").into(),
        };
        assert!(clearly_worse(&d(0.7, 0.6, "lower")));
        assert!(!clearly_worse(&d(0.7, 0.8, "higher")));
        assert!(clearly_worse(&d(0.9, 0.95, "higher")));
        // Overshoot: from 0.05 under the level to 0.15 over it is further from 0.8, as the bench's
        // `named_regressions` reads coverage.
        assert!(clearly_worse(&d(0.75, 0.95, "higher")));
        // Across the level but closer to it: better, not worse.
        assert!(!clearly_worse(&d(0.65, 0.85, "higher")));
        assert!(!clearly_worse(&d(0.9, 0.99, "no clear difference")));
    }
}
