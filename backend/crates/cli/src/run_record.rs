//! The run record (`run-record-v1`, ADR 0119 and its Amendment 1, #57): what one `cli bench run`
//! measured and everything needed to compare it fairly with another run. Besides the KPIs it
//! holds the algorithm (its id and the whole manifest), the commit and whether the tree was
//! clean, the suite with its seeds and data checksums, the machine (CPU model, cores, RAM, OS),
//! the Stockfish banner and binary sha256, the engine count and the duration of each stage.
//!
//! Every run writes it to `run-record.json` next to `bench-results.json`; `--record FILE` also
//! appends it to a `bench-history-v1` JSON, which `site/scripts/kpi-charts.mjs` reads. Its JSON
//! Schema is `bench/run-record.schema.json`. The JSON is written from a `serde_json::Value`, so its
//! keys are sorted and two records of the same run are byte-identical.

use std::collections::BTreeMap;
use std::path::{Path, PathBuf};

use bench::kpi::{Kpi, Unit};
use bench::run::{RunOutput, Stage};
use bench::suite::Suite;
use serde::{Deserialize, Serialize};
use serde_json::Value;

/// The bench history's schemas (`site/scripts/kpi-charts.mjs` reads them).
pub const HISTORY_SCHEMA: &str = "bench-history-v1";
pub const RUN_SCHEMA: &str = "run-record-v1";
/// The record every run writes into its `--out` directory.
pub const RUN_RECORD_FILE: &str = "run-record.json";
/// The JSON Schema of a record, from the repository root.
pub const RUN_RECORD_SCHEMA_PATH: &str = "bench/run-record.schema.json";

/// One run of the bench history: the leaderboard's `{value, interval, level}` per metric, and the
/// run's provenance. The provenance fields are optional when read, so records written before
/// ADR 0119 Amendment 1 still parse; every record written now has them.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct RunRecord {
    pub schema: String,
    pub suite: String,
    /// `YYYY-MM-DD`, UTC.
    pub date: String,
    pub algorithm_id: String,
    /// The git commit of the build, when known (`GITHUB_SHA`, else `git rev-parse HEAD`).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub commit: Option<String>,
    /// The suite's players and seeds, digested: two runs with the same value ran the same players.
    pub seeds: String,
    /// `synthetic`: Tier 1 players.
    pub tier: String,
    pub engines: usize,
    pub nodes: u64,
    pub metrics: BTreeMap<String, Kpi>,
    /// The whole algorithm manifest (`algorithm/manifest.json`, ADR 0105) the build carried.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub manifest: Option<Value>,
    /// Whether the working tree had no change against the commit, leaving out the run's own
    /// output; null when git could not tell (or the record predates it). Always written.
    #[serde(default)]
    pub clean_tree: Option<bool>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub inputs: Option<Inputs>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub machine: Option<Machine>,
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stockfish: Option<Stockfish>,
    /// Each stage of the run in order, with its wall-clock seconds.
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub stages: Option<Vec<Stage>>,
    /// One row per player, what the KPIs are computed from (`bench::kpi::Unit`), so
    /// `cli bench compare` can bootstrap two records over their players (ADR 0119 Amendment 2).
    #[serde(default, skip_serializing_if = "Option::is_none")]
    pub units: Option<Vec<Unit>>,
}

/// What the run read: every player's seed and the sha256 of each input.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Inputs {
    /// Player name to seed.
    pub seeds: BTreeMap<String, u32>,
    /// The suite's checkpoints (game counts).
    pub checkpoints: Vec<usize>,
    /// Input name to sha256 hex: `suite` (the suite's canonical JSON) always, and `suite_file` and
    /// `baseline` when the run read those files.
    pub checksums: BTreeMap<String, String>,
}

/// The machine the run ran on. A value the platform does not expose is null.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Machine {
    pub cpu_model: Option<String>,
    /// Logical CPUs available to the process.
    pub cores: Option<usize>,
    pub ram_bytes: Option<u64>,
    /// The distribution's name (`PRETTY_NAME`), else the OS family.
    pub os: String,
    pub kernel: Option<String>,
    pub arch: String,
}

/// The Stockfish build that searched.
#[derive(Clone, Debug, PartialEq, Serialize, Deserialize)]
pub struct Stockfish {
    /// `engine::version::stockfish_version`'s banner, null when the probe failed.
    pub banner: Option<String>,
    /// The binary's sha256 hex, null when it could not be read.
    pub sha256: Option<String>,
}

/// Everything about a run that its results do not hold.
#[derive(Clone, Debug)]
pub struct Provenance {
    pub algorithm_id: String,
    pub manifest: Value,
    pub commit: Option<String>,
    pub clean_tree: Option<bool>,
    pub machine: Machine,
    pub stockfish: Stockfish,
    /// Checksums of input files besides the suite (`suite_file`, `baseline`).
    pub files: BTreeMap<String, String>,
}

/// FNV-1a 64 of the suite's `name=seed;` list, with its name: `smoke:0123456789abcdef`.
pub fn seeds_digest(s: &Suite) -> String {
    let mut h: u64 = 0xcbf2_9ce4_8422_2325;
    for p in &s.players {
        for b in format!("{}={};", p.name, p.seed).bytes() {
            h ^= u64::from(b);
            h = h.wrapping_mul(0x0000_0100_0000_01b3);
        }
    }
    format!("{}:{h:016x}", s.name)
}

/// The sha256 of the suite's canonical JSON (sorted keys, no whitespace).
pub fn suite_checksum(s: &Suite) -> String {
    let v = serde_json::to_value(s).unwrap_or(Value::Null);
    algo::sha256_hex(algo::canonical(&v).as_bytes())
}

/// The record of a finished run.
pub fn record(out: &RunOutput, p: &Provenance, date: time::Date, engines: usize) -> RunRecord {
    let mut checksums = p.files.clone();
    checksums.insert("suite".to_owned(), suite_checksum(&out.suite));
    RunRecord {
        schema: RUN_SCHEMA.to_owned(),
        suite: out.suite.name.clone(),
        date: format!(
            "{:04}-{:02}-{:02}",
            date.year(),
            u8::from(date.month()),
            date.day()
        ),
        algorithm_id: p.algorithm_id.clone(),
        commit: p.commit.clone().filter(|c| !c.trim().is_empty()),
        seeds: seeds_digest(&out.suite),
        tier: "synthetic".to_owned(),
        engines,
        nodes: out.suite.nodes,
        metrics: out.scorecard.kpis.clone(),
        manifest: Some(p.manifest.clone()),
        clean_tree: p.clean_tree,
        inputs: Some(Inputs {
            seeds: out
                .suite
                .players
                .iter()
                .map(|pl| (pl.name.clone(), pl.seed))
                .collect(),
            checkpoints: out.suite.checkpoints.clone(),
            checksums,
        }),
        machine: Some(p.machine.clone()),
        stockfish: Some(p.stockfish.clone()),
        stages: Some(out.stages.clone()),
        units: Some(bench::results::units(&out.players)),
    }
}

/// A path part made safe: anything but ASCII letters, digits, `.`, `_`, `+` and `-` becomes `-`.
fn path_part(s: &str) -> String {
    s.chars()
        .map(|c| {
            if c.is_ascii_alphanumeric() || matches!(c, '.' | '_' | '+' | '-') {
                c
            } else {
                '-'
            }
        })
        .collect()
}

/// Which run wrote a `bench-history` record: the weekly schedule or a release. Part of the
/// record's path, so a release and the weekly run on the same day keep a record each.
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
pub enum RunKind {
    Weekly,
    Release,
}

impl RunKind {
    pub fn parse(s: &str) -> Option<RunKind> {
        match s {
            "weekly" => Some(RunKind::Weekly),
            "release" => Some(RunKind::Release),
            _ => None,
        }
    }
    pub fn as_str(self) -> &'static str {
        match self {
            RunKind::Weekly => "weekly",
            RunKind::Release => "release",
        }
    }
}

/// Where a record lives on the `bench-history` branch (#58, ADR 0119 Amendment 2):
/// `runs/<date>-<suite>-<algorithm_id>-<kind>.json`.
pub fn history_path(rec: &RunRecord, kind: RunKind) -> String {
    format!(
        "runs/{}-{}-{}-{}.json",
        path_part(&rec.date),
        path_part(&rec.suite),
        path_part(&rec.algorithm_id),
        kind.as_str()
    )
}

/// Writes the record under `dir` at its [`history_path`] and returns that path, so a workflow
/// can copy `dir` onto the `bench-history` branch as it is.
pub fn write_history(dir: &Path, rec: &RunRecord, kind: RunKind) -> Result<PathBuf, String> {
    let path = dir.join(history_path(rec, kind));
    if let Some(parent) = path.parent() {
        std::fs::create_dir_all(parent).map_err(|e| format!("{}: {e}", parent.display()))?;
    }
    std::fs::write(&path, to_json(rec)?).map_err(|e| format!("{}: {e}", path.display()))?;
    Ok(path)
}

/// The record's JSON: two-space pretty, sorted keys, a final newline.
pub fn to_json(rec: &RunRecord) -> Result<String, String> {
    let v = serde_json::to_value(rec).map_err(|e| e.to_string())?;
    let mut text = serde_json::to_string_pretty(&v).map_err(|e| e.to_string())?;
    text.push('\n');
    Ok(text)
}

/// Writes [`RUN_RECORD_FILE`] into `dir`.
pub fn write_record(dir: &Path, rec: &RunRecord) -> Result<(), String> {
    let path = dir.join(RUN_RECORD_FILE);
    std::fs::create_dir_all(dir).map_err(|e| format!("{}: {e}", dir.display()))?;
    std::fs::write(&path, to_json(rec)?).map_err(|e| format!("{}: {e}", path.display()))
}

/// Appends `rec` to the history at `path` (a new history when the file is missing). The runs
/// already there are kept as they are.
pub fn append_record(path: &Path, rec: &RunRecord) -> Result<(), String> {
    let mut h: Value = match std::fs::read_to_string(path) {
        Ok(s) => serde_json::from_str(&s).map_err(|e| format!("{}: {e}", path.display()))?,
        Err(e) if e.kind() == std::io::ErrorKind::NotFound => {
            serde_json::json!({ "schema": HISTORY_SCHEMA, "runs": [] })
        }
        Err(e) => return Err(format!("{}: {e}", path.display())),
    };
    if h.get("schema").and_then(|v| v.as_str()) != Some(HISTORY_SCHEMA) {
        return Err(format!("{}: not a {HISTORY_SCHEMA}", path.display()));
    }
    let runs = h
        .get_mut("runs")
        .and_then(|r| r.as_array_mut())
        .ok_or_else(|| format!("{}: runs is not a list", path.display()))?;
    runs.push(serde_json::to_value(rec).map_err(|e| e.to_string())?);
    let mut text = serde_json::to_string_pretty(&h).map_err(|e| e.to_string())?;
    text.push('\n');
    std::fs::write(path, text).map_err(|e| format!("{}: {e}", path.display()))
}

// ---- probes -------------------------------------------------------------------------------------

/// The sha256 hex of a file's bytes, as they are (no line-ending normalisation).
pub fn file_sha256(path: &Path) -> Option<String> {
    std::fs::read(path).ok().map(|b| algo::sha256_hex(&b))
}

/// The CPU model from `/proc/cpuinfo`'s text: the first `model name` (x86), else `Model` or
/// `Hardware` (ARM).
pub fn cpu_model_of(cpuinfo: &str) -> Option<String> {
    for key in ["model name", "Model", "Hardware"] {
        let found = cpuinfo.lines().find_map(|l| {
            let (k, v) = l.split_once(':')?;
            (k.trim() == key && !v.trim().is_empty()).then(|| v.trim().to_owned())
        });
        if found.is_some() {
            return found;
        }
    }
    None
}

/// `MemTotal` from `/proc/meminfo`'s text, in bytes.
pub fn ram_bytes_of(meminfo: &str) -> Option<u64> {
    let line = meminfo.lines().find(|l| l.starts_with("MemTotal:"))?;
    let mut parts = line["MemTotal:".len()..].split_whitespace();
    let n: u64 = parts.next()?.parse().ok()?;
    match parts.next() {
        Some("kB") => n.checked_mul(1024),
        None => Some(n),
        Some(_) => None,
    }
}

/// `PRETTY_NAME` from `/etc/os-release`'s text, unquoted.
pub fn os_name_of(os_release: &str) -> Option<String> {
    let v = os_release
        .lines()
        .find_map(|l| l.strip_prefix("PRETTY_NAME="))?
        .trim()
        .trim_matches('"')
        .trim();
    (!v.is_empty()).then(|| v.to_owned())
}

/// Whether `git status --porcelain -z --untracked-files=all` lists nothing but `own` (paths
/// relative to the top of the repository): a clean tree, the run's own output aside.
pub fn clean_of(porcelain_z: &str, own: &[String]) -> bool {
    let mut entries = porcelain_z.split('\0').filter(|e| !e.is_empty());
    while let Some(e) = entries.next() {
        let (status, path) = (e.get(..2).unwrap_or(""), e.get(3..).unwrap_or(e));
        if status.contains('R') || status.contains('C') {
            // A rename or copy is followed by its source path.
            entries.next();
        }
        if !own.iter().any(|o| o == path) {
            return false;
        }
    }
    true
}

/// The files a run writes into `out`: `bench-results.json`, `bench-scorecard.md` and
/// `run-record.json`.
pub fn own_outputs(out: &Path) -> Vec<PathBuf> {
    [
        bench::run::RESULTS_FILE,
        bench::run::SCORECARD_FILE,
        RUN_RECORD_FILE,
    ]
    .into_iter()
    .map(|f| out.join(f))
    .collect()
}

/// `path` relative to `top` with `/` separators, resolving the directory that holds it (which
/// may not exist yet, nor the file).
fn relative_to(top: &Path, path: &Path) -> Option<String> {
    let abs = std::path::absolute(path).ok()?;
    let (dir, name) = (abs.parent()?, abs.file_name()?);
    let dir = dir.canonicalize().unwrap_or_else(|_| dir.to_path_buf());
    let rel = dir.join(name).strip_prefix(top).ok()?.to_path_buf();
    Some(
        rel.components()
            .map(|c| c.as_os_str().to_string_lossy().into_owned())
            .collect::<Vec<_>>()
            .join("/"),
    )
}

fn read(path: &str) -> Option<String> {
    std::fs::read_to_string(path).ok()
}

/// The machine this process runs on (Linux reads `/proc` and `/etc/os-release`; elsewhere only
/// the cores, the OS family and the architecture are known).
pub fn machine() -> Machine {
    Machine {
        cpu_model: read("/proc/cpuinfo").and_then(|t| cpu_model_of(&t)),
        cores: std::thread::available_parallelism().ok().map(usize::from),
        ram_bytes: read("/proc/meminfo").and_then(|t| ram_bytes_of(&t)),
        os: read("/etc/os-release")
            .and_then(|t| os_name_of(&t))
            .unwrap_or_else(|| std::env::consts::OS.to_owned()),
        kernel: read("/proc/sys/kernel/osrelease")
            .map(|k| k.trim().to_owned())
            .filter(|k| !k.is_empty()),
        arch: std::env::consts::ARCH.to_owned(),
    }
}

/// `git <args>` in `root`, its trimmed stdout when it succeeds. The checkout may belong to
/// another user (a container's mount), so every directory is trusted for this read.
fn git_raw(root: &Path, args: &[&str]) -> Option<String> {
    let out = std::process::Command::new("git")
        .arg("-c")
        .arg("safe.directory=*")
        .arg("-C")
        .arg(root)
        .args(args)
        .output()
        .ok()?;
    out.status
        .success()
        .then(|| String::from_utf8_lossy(&out.stdout).into_owned())
}

fn git(root: &Path, args: &[&str]) -> Option<String> {
    git_raw(root, args).map(|s| s.trim().to_owned())
}

/// The commit (`GITHUB_SHA` when set, else `HEAD`) and whether the tree is clean, read in the
/// repository at `root`; each is `None` when git cannot tell. The files in `own` (the run's own
/// output, [`own_outputs`]) never count as changes.
pub fn git_state(
    root: &Path,
    github_sha: Option<String>,
    own: &[PathBuf],
) -> (Option<String>, Option<bool>) {
    let commit = github_sha
        .filter(|s| !s.trim().is_empty())
        .or_else(|| git(root, &["rev-parse", "HEAD"]).filter(|s| !s.is_empty()));
    let clean = git(root, &["rev-parse", "--show-toplevel"])
        .and_then(|t| Path::new(&t).canonicalize().ok())
        .and_then(|top| {
            let own: Vec<String> = own.iter().filter_map(|p| relative_to(&top, p)).collect();
            git_raw(
                &top,
                &["status", "--porcelain", "-z", "--untracked-files=all"],
            )
            .map(|s| clean_of(&s, &own))
        });
    (commit, clean)
}

/// The Stockfish banner and the binary's sha256.
pub async fn stockfish(path: &Path) -> Stockfish {
    Stockfish {
        banner: engine::version::stockfish_version(path, std::time::Duration::from_secs(10))
            .await
            .ok(),
        sha256: file_sha256(path),
    }
}

#[cfg(test)]
pub(crate) mod tests {
    use super::*;

    pub(crate) fn provenance() -> Provenance {
        let manifest: Value = serde_json::from_str(common::algorithm::manifest()).unwrap();
        Provenance {
            algorithm_id: common::algorithm::id().to_owned(),
            manifest,
            commit: Some("0123456789abcdef0123456789abcdef01234567".into()),
            clean_tree: Some(true),
            machine: Machine {
                cpu_model: Some("Test CPU".into()),
                cores: Some(8),
                ram_bytes: Some(16 << 30),
                os: "Debian GNU/Linux 13 (trixie)".into(),
                kernel: Some("6.6.0".into()),
                arch: "x86_64".into(),
            },
            stockfish: Stockfish {
                banner: Some("Stockfish 19 by the Stockfish developers".into()),
                sha256: Some("ab".repeat(32)),
            },
            files: BTreeMap::from([("baseline".to_owned(), "cd".repeat(32))]),
        }
    }

    #[test]
    fn a_record_carries_its_players_units_and_names_its_history_path() {
        let out = crate::bench_cmd::tests::output([Some(1), Some(1), None, Some(2)]);
        let date = time::Date::from_calendar_date(2026, time::Month::December, 1).unwrap();
        let mut rec = record(&out, &provenance(), date, 4);
        assert_eq!(
            rec.units.as_deref(),
            Some(bench::results::units(&out.players).as_slice())
        );
        rec.algorithm_id = "algo-7.0.0+0123456789ab".into();
        assert_eq!(
            history_path(&rec, RunKind::Weekly),
            "runs/2026-12-01-smoke-algo-7.0.0+0123456789ab-weekly.json"
        );
        rec.suite = "full".into();
        // A release and the weekly run on the same day and algorithm keep a record each.
        assert_eq!(
            history_path(&rec, RunKind::Weekly),
            "runs/2026-12-01-full-algo-7.0.0+0123456789ab-weekly.json"
        );
        assert_eq!(
            history_path(&rec, RunKind::Release),
            "runs/2026-12-01-full-algo-7.0.0+0123456789ab-release.json"
        );
        assert_eq!(RunKind::parse("release"), Some(RunKind::Release));
        assert_eq!(RunKind::parse("weekly"), Some(RunKind::Weekly));
        assert_eq!(RunKind::parse("nightly"), None);
        // A lab suite's name cannot leave runs/ or make a path git refuses.
        rec.suite = "../exp 6/x".into();
        assert_eq!(
            history_path(&rec, RunKind::Weekly),
            "runs/2026-12-01-..-exp-6-x-algo-7.0.0+0123456789ab-weekly.json"
        );
        let dir = std::env::temp_dir().join(format!("bench-hist-{}", std::process::id()));
        let _ = std::fs::remove_dir_all(&dir);
        rec.suite = "full".into();
        let path = write_history(&dir, &rec, RunKind::Release).unwrap();
        assert_eq!(
            path,
            dir.join("runs/2026-12-01-full-algo-7.0.0+0123456789ab-release.json")
        );
        let back: RunRecord =
            serde_json::from_str(&std::fs::read_to_string(&path).unwrap()).unwrap();
        assert_eq!(back, rec);
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn a_record_holds_the_algorithm_the_machine_the_seeds_and_the_stages() {
        let out = crate::bench_cmd::tests::output([Some(1), Some(1), None, Some(2)]);
        let date = time::Date::from_calendar_date(2026, time::Month::December, 1).unwrap();
        let p = provenance();
        let rec = record(&out, &p, date, 4);
        assert_eq!(rec.schema, RUN_SCHEMA);
        assert_eq!(rec.algorithm_id, common::algorithm::id());
        let manifest = rec.manifest.as_ref().unwrap();
        assert_eq!(manifest["id"], rec.algorithm_id);
        assert!(manifest.get("components").is_some());
        assert_eq!(rec.commit.as_deref(), p.commit.as_deref());
        assert_eq!(rec.clean_tree, Some(true));
        let inputs = rec.inputs.as_ref().unwrap();
        assert_eq!(inputs.seeds.len(), out.suite.players.len());
        for pl in &out.suite.players {
            assert_eq!(inputs.seeds[&pl.name], pl.seed);
        }
        assert_eq!(inputs.checkpoints, out.suite.checkpoints);
        assert_eq!(inputs.checksums["suite"], suite_checksum(&out.suite));
        assert_eq!(inputs.checksums["suite"].len(), 64);
        assert_eq!(inputs.checksums["baseline"], "cd".repeat(32));
        assert_eq!(rec.machine.as_ref(), Some(&p.machine));
        assert_eq!(rec.stockfish.as_ref(), Some(&p.stockfish));
        assert_eq!(rec.engines, 4);
        let stages = rec.stages.as_ref().unwrap();
        assert_eq!(
            stages.iter().map(|s| s.name.as_str()).collect::<Vec<_>>(),
            ["database", "engines", "players", "score", "teardown"]
        );
        // Deterministic: the same run gives byte-identical JSON, with sorted keys.
        let a = to_json(&rec).unwrap();
        assert_eq!(a, to_json(&record(&out, &p, date, 4)).unwrap());
        assert!(a.ends_with('\n'));
        // Top-level keys (two-space indent) appear in sorted order.
        let keys: Vec<&str> = a
            .lines()
            .filter_map(|l| l.strip_prefix("  \"")?.split_once('"').map(|(k, _)| k))
            .collect();
        assert!(keys.len() > 10, "{keys:?}");
        assert!(
            keys.windows(2).all(|w| w[0] < w[1]),
            "keys not sorted: {keys:?}"
        );
        // It round-trips, and the suite checksum moves with a seed.
        let back: RunRecord = serde_json::from_str(&a).unwrap();
        assert_eq!(back, rec);
        let mut other = out.suite.clone();
        other.players[0].seed += 1;
        assert_ne!(suite_checksum(&other), suite_checksum(&out.suite));
    }

    #[test]
    fn an_unknown_tree_state_is_null_not_missing() {
        let out = crate::bench_cmd::tests::output([None, None, None, None]);
        let date = time::Date::from_calendar_date(2026, time::Month::December, 1).unwrap();
        let mut p = provenance();
        p.clean_tree = None;
        p.commit = Some("  ".into());
        let v: Value = serde_json::from_str(&to_json(&record(&out, &p, date, 1)).unwrap()).unwrap();
        assert_eq!(v["clean_tree"], Value::Null);
        assert!(v.get("commit").is_none());
    }

    #[test]
    fn an_unknown_tree_state_survives_a_parse_and_write() {
        let mut fixture = repo_file("bench/run-record.example.json");
        fixture["clean_tree"] = Value::Null;
        let rec: RunRecord = serde_json::from_value(fixture.clone()).unwrap();
        let again: Value = serde_json::from_str(&to_json(&rec).unwrap()).unwrap();
        assert_eq!(again["clean_tree"], Value::Null);
        assert_eq!(again, fixture);
        assert_eq!(schema_errors(&again), Vec::<String>::new());
    }

    /// A throwaway repository with one commit, at `dir`.
    fn repo(dir: &Path) {
        let _ = std::fs::remove_dir_all(dir);
        std::fs::create_dir_all(dir).unwrap();
        std::fs::write(dir.join("tracked.txt"), "x\n").unwrap();
        for args in [
            &["init", "-q"][..],
            &["add", "tracked.txt"],
            &[
                "-c",
                "user.name=t",
                "-c",
                "user.email=t@example.invalid",
                "commit",
                "-q",
                "-m",
                "init",
            ],
        ] {
            assert!(
                std::process::Command::new("git")
                    .arg("-C")
                    .arg(dir)
                    .args(args)
                    .status()
                    .unwrap()
                    .success()
            );
        }
    }

    #[test]
    fn the_run_s_own_output_does_not_dirty_the_tree() {
        let dir = std::env::temp_dir().join(format!("run-record-git-{}", std::process::id()));
        repo(&dir);
        // A previous run's output, written with the default `--out .` at the root.
        for f in [
            bench::run::RESULTS_FILE,
            bench::run::SCORECARD_FILE,
            RUN_RECORD_FILE,
        ] {
            std::fs::write(dir.join(f), "{}").unwrap();
        }
        let own = own_outputs(&dir);
        assert_eq!(git_state(&dir, None, &own).1, Some(true));
        // In a subdirectory too (`--out bench-out`).
        let sub = dir.join("bench-out");
        std::fs::create_dir_all(&sub).unwrap();
        std::fs::write(sub.join(RUN_RECORD_FILE), "{}").unwrap();
        let mut own2 = own.clone();
        own2.extend(own_outputs(&sub));
        assert_eq!(git_state(&dir, None, &own2).1, Some(true));
        // Anything else still counts.
        std::fs::write(dir.join("other.txt"), "y").unwrap();
        assert_eq!(git_state(&dir, None, &own2).1, Some(false));
        std::fs::remove_file(dir.join("other.txt")).unwrap();
        std::fs::write(dir.join("tracked.txt"), "changed\n").unwrap();
        assert_eq!(git_state(&dir, None, &own2).1, Some(false));
        std::fs::remove_dir_all(&dir).unwrap();
    }

    #[test]
    fn a_record_written_before_the_provenance_still_parses() {
        let old = r#"{"schema":"run-record-v1","suite":"full","date":"2026-11-26",
            "algorithm_id":"algo-5.0.0+3cabedf4c935","seeds":"fixture","tier":"synthetic",
            "engines":4,"nodes":1000000,"metrics":{}}"#;
        let r: RunRecord = serde_json::from_str(old).unwrap();
        assert!(r.manifest.is_none() && r.machine.is_none() && r.stages.is_none());
        assert!(r.clean_tree.is_none());
    }

    #[test]
    fn bench_results_written_before_the_stages_still_parse() {
        // `cli bench compare` and the lab read older bench-results.json files.
        let out = crate::bench_cmd::tests::output([Some(1), None, None, None]);
        let mut v = serde_json::to_value(&out).unwrap();
        v.as_object_mut().unwrap().remove("stages");
        let back: RunOutput = serde_json::from_value(v).unwrap();
        assert!(back.stages.is_empty());
        assert!(serde_json::to_value(&back).unwrap().get("stages").is_none());
    }

    #[test]
    fn the_machine_is_read_from_proc_and_os_release() {
        let cpuinfo = "processor\t: 0\nvendor_id\t: GenuineIntel\nmodel name\t: Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz\n\nprocessor\t: 1\nmodel name\t: Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz\n";
        assert_eq!(
            cpu_model_of(cpuinfo).as_deref(),
            Some("Intel(R) Xeon(R) Platinum 8370C CPU @ 2.80GHz")
        );
        assert_eq!(
            cpu_model_of("processor : 0\nHardware : BCM2835\nModel : Raspberry Pi 4\n").as_deref(),
            Some("Raspberry Pi 4")
        );
        assert_eq!(cpu_model_of("processor : 0\n"), None);
        assert_eq!(
            ram_bytes_of("MemTotal:       16318412 kB\nMemFree: 1 kB\n"),
            Some(16_318_412 * 1024)
        );
        assert_eq!(ram_bytes_of("MemFree: 1 kB\n"), None);
        assert_eq!(
            os_name_of("NAME=\"Debian GNU/Linux\"\nPRETTY_NAME=\"Debian GNU/Linux 13 (trixie)\"\n")
                .as_deref(),
            Some("Debian GNU/Linux 13 (trixie)")
        );
        assert_eq!(os_name_of("NAME=x\n"), None);
        let own = ["bench-out/run-record.json".to_owned()];
        assert!(clean_of("", &own));
        assert!(clean_of("?? bench-out/run-record.json\0", &own));
        assert!(!clean_of(" M backend/crates/bench/src/run.rs\0", &own));
        assert!(!clean_of("?? bench-out/run-record.json\0?? x\0", &own));
        // A rename's source path is not a change of its own.
        assert!(!clean_of("R  new.rs\0bench-out/run-record.json\0", &own));
        let m = machine();
        assert!(!m.os.is_empty() && !m.arch.is_empty());
        assert!(m.cores.unwrap_or(1) >= 1);
    }

    #[test]
    fn a_file_digest_is_the_sha256_of_its_bytes() {
        let dir = std::env::temp_dir().join(format!("run-record-{}", std::process::id()));
        std::fs::create_dir_all(&dir).unwrap();
        let f = dir.join("bin");
        std::fs::write(&f, b"abc\r\n").unwrap();
        // sha256("abc\r\n"): the bytes as they are, CRLF kept.
        assert_eq!(
            file_sha256(&f).as_deref(),
            Some("552bab6864c7a7b69a502ed1854b9245c0e1a30f008aaa0b281da62585fdb025")
        );
        assert_eq!(file_sha256(&dir.join("missing")), None);
        std::fs::remove_dir_all(&dir).unwrap();
    }

    fn repo_file(rel: &str) -> Value {
        let path = algo::repo_root().join(rel);
        serde_json::from_str(&std::fs::read_to_string(&path).unwrap()).unwrap()
    }

    fn schema_errors(doc: &Value) -> Vec<String> {
        let schema = repo_file(RUN_RECORD_SCHEMA_PATH);
        let v = jsonschema::options()
            .build(&schema)
            .expect("the schema compiles");
        v.iter_errors(doc).map(|e| e.to_string()).collect()
    }

    #[test]
    fn the_schema_accepts_the_fixture_and_a_written_record() {
        let fixture = repo_file("bench/run-record.example.json");
        assert_eq!(schema_errors(&fixture), Vec::<String>::new());
        // The fixture is a record the code reads back.
        let back: RunRecord = serde_json::from_value(fixture.clone()).unwrap();
        assert_eq!(serde_json::to_value(&back).unwrap(), fixture);
        let out = crate::bench_cmd::tests::output([Some(1), Some(1), None, Some(2)]);
        let date = time::Date::from_calendar_date(2026, time::Month::December, 1).unwrap();
        let rec: Value =
            serde_json::from_str(&to_json(&record(&out, &provenance(), date, 4)).unwrap()).unwrap();
        assert_eq!(schema_errors(&rec), Vec::<String>::new());
    }

    #[test]
    fn the_schema_refuses_a_record_without_its_provenance() {
        let fixture = repo_file("bench/run-record.example.json");
        for key in [
            "manifest",
            "machine",
            "stockfish",
            "inputs",
            "stages",
            "clean_tree",
            "units",
        ] {
            let mut bad = fixture.clone();
            bad.as_object_mut().unwrap().remove(key);
            assert!(!schema_errors(&bad).is_empty(), "{key} is required");
        }
        let mut bad = fixture.clone();
        bad["stockfish"]["sha256"] = Value::from("not hex");
        assert!(!schema_errors(&bad).is_empty());
        let mut bad = fixture;
        bad["schema"] = Value::from("run-record-v0");
        assert!(!schema_errors(&bad).is_empty());
    }
}
