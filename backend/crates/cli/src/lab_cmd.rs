//! `cli lab analyse|profile|rank|tag-motifs|trajectory|timeline|...` (ADR 0106): the lab bridge.
//! Each reads one JSON request on stdin and writes one JSON response on stdout (`lab/schemas/`);
//! logs go to stderr. `profile`, `rank`, `tag-motifs`, `trajectory`, `timeline` and `reference`
//! (the band reference over supplied key counts, ADR 0124) are pure functions of their input. `analyse` needs `DATABASE_URL` (a throwaway database is created next
//! to it and dropped) and `STOCKFISH_PATH`. Exit codes: 0 done, 1 usage, input or run error.
//!
//! The pipeline (ADR 0120): `--pipeline <file>` runs that spec, and a `pipeline` field in a
//! `profile`, `rank` or `analyse` request wins over it. Their responses stamp the spec's own
//! algorithm id (`algo::with_spec`); the champion's is this build's id. `ALGO_VARIANT=<name>` is
//! the shim of ADR 0111: the champion with that prior rule, stamped with this build's id as
//! before, so frozen analyses still run. It cannot be combined with `--pipeline`.

use std::io::Read;
use std::path::PathBuf;

use bench::depth::{EvaluateOptions, EvaluateRequest, JudgeRequest, PositionsRequest};
use bench::lab::{AnalyseOptions, AnalyseRequest, ProfileRequest, RankRequest, TagMotifsRequest};
use bench::lab_rules::{TimelineRequest, TrajectoryRequest};
use bench::observe::ObserveRequest;
use bench::pipeline::PipelineSpec;
use bench::reference::ReferenceRequest;

pub const LAB_USAGE: &str = "usage: cli lab analyse|profile|rank|tag-motifs|trajectory|timeline|\
     positions|evaluate|judge|observe|reference [--pipeline spec.json] < request.json > \
     response.json";

/// The id of the algorithm that answers: this build's manifest id (ADR 0105), the same one every
/// writer stamps on its rows. `cli algo show --json` prints the whole manifest.
pub fn algorithm_id() -> &'static str {
    common::algorithm::id()
}

/// The algorithm id of `spec`: this build's manifest with `spec` embedded (ADR 0120). The
/// champion's is [`algorithm_id`].
pub fn spec_id(spec: &PipelineSpec) -> anyhow::Result<String> {
    let manifest =
        algo::Manifest::from_value(&serde_json::from_str(common::algorithm::manifest())?)?;
    Ok(algo::with_spec(&manifest, spec)?.id())
}

/// The pipeline a call runs and the algorithm id its responses stamp.
#[derive(Clone, Debug, PartialEq)]
pub struct Selected {
    pub spec: PipelineSpec,
    pub algorithm_id: String,
}

impl Selected {
    /// Production: the champion and this build's id.
    pub fn champion() -> Selected {
        Selected {
            spec: PipelineSpec::champion(),
            algorithm_id: algorithm_id().to_owned(),
        }
    }

    /// `spec` with its own id; a spec the estimate cannot run is refused.
    pub fn of(spec: PipelineSpec) -> anyhow::Result<Selected> {
        let algorithm_id = spec_id(&spec)?;
        Ok(Selected { spec, algorithm_id })
    }

    /// The `ALGO_VARIANT` shim: the champion with the variant's prior, stamped with this build's
    /// id (what frozen analyses compare with `cli algo show`).
    pub fn variant(spec: PipelineSpec) -> Selected {
        Selected {
            spec,
            algorithm_id: algorithm_id().to_owned(),
        }
    }

    /// A request's own `pipeline` wins over the call's.
    fn or_request(&self, request: Option<&PipelineSpec>) -> anyhow::Result<Selected> {
        match request {
            Some(spec) => Selected::of(spec.clone()),
            None => Ok(self.clone()),
        }
    }
}

/// A spec file (`algorithm/pipelines/champion.json` is one).
pub fn read_pipeline(path: &std::path::Path) -> anyhow::Result<PipelineSpec> {
    let text = std::fs::read_to_string(path)
        .map_err(|e| anyhow::anyhow!("reading {}: {e}", path.display()))?;
    serde_json::from_str(&text).map_err(|e| anyhow::anyhow!("{}: {e}", path.display()))
}

/// The command and the call's pipeline from `lab <cmd> [--pipeline <file>]` and `ALGO_VARIANT`.
pub fn select(
    argv: &[String],
    env: &dyn Fn(&str) -> Option<String>,
) -> Result<(String, Selected), String> {
    let (cmd, file) = match argv {
        [lab, cmd] if lab == "lab" => (cmd.clone(), None),
        [lab, cmd, flag, file] if lab == "lab" && flag == "--pipeline" => {
            (cmd.clone(), Some(PathBuf::from(file)))
        }
        _ => return Err(LAB_USAGE.to_owned()),
    };
    let variant =
        bench::variant_from_env(env("ALGO_VARIANT")).map_err(|e| format!("ALGO_VARIANT: {e}"))?;
    let selected = match (file, variant) {
        (Some(_), Some(_)) => {
            return Err("give --pipeline or ALGO_VARIANT, not both".to_owned());
        }
        (Some(file), None) => read_pipeline(&file)
            .and_then(Selected::of)
            .map_err(|e| format!("--pipeline: {e:#}"))?,
        (None, Some((name, spec))) => {
            eprintln!("lab: algorithm variant {name}");
            Selected::variant(spec)
        }
        (None, None) => Selected::champion(),
    };
    Ok((cmd, selected))
}

/// Pretty JSON with a final newline: the same response is the same bytes.
pub fn to_output<T: serde::Serialize>(v: &T) -> anyhow::Result<String> {
    let mut s = serde_json::to_string_pretty(v)?;
    s.push('\n');
    Ok(s)
}

/// The request; serde_json's message names the line and column of a bad field.
fn parse<T: serde::de::DeserializeOwned>(input: &str) -> anyhow::Result<T> {
    Ok(serde_json::from_str(input)?)
}

/// `profile`, `rank`, `tag-motifs`, `trajectory`, `timeline` or `reference` on a request string
/// (no I/O): what the tests and the golden files use. The champion, unless the request names a pipeline.
pub fn run_pure(cmd: &str, input: &str) -> anyhow::Result<String> {
    run_pure_with(cmd, input, &Selected::champion())
}

/// [`run_pure`] under the call's pipeline `sel`.
pub fn run_pure_with(cmd: &str, input: &str, sel: &Selected) -> anyhow::Result<String> {
    let id = sel.algorithm_id.as_str();
    match cmd {
        "profile" => {
            let req = parse::<ProfileRequest>(input)?;
            let sel = sel.or_request(req.pipeline.as_ref())?;
            to_output(&bench::lab::profile(&req, &sel.spec, &sel.algorithm_id)?)
        }
        "rank" => {
            let req = parse::<RankRequest>(input)?;
            let sel = sel.or_request(req.pipeline.as_ref())?;
            to_output(&bench::lab::rank(&req, &sel.spec, &sel.algorithm_id)?)
        }
        "tag-motifs" => to_output(&bench::lab::tag_motifs(
            &parse::<TagMotifsRequest>(input)?,
            id,
        )?),
        "trajectory" => to_output(&bench::lab_rules::trajectory(
            &parse::<TrajectoryRequest>(input)?,
            id,
        )?),
        "timeline" => to_output(&bench::lab_rules::timeline(
            &parse::<TimelineRequest>(input)?,
            id,
        )?),
        "reference" => to_output(&bench::reference::reference(
            &parse::<ReferenceRequest>(input)?,
            id,
        )?),
        _ => anyhow::bail!("{LAB_USAGE}"),
    }
}

/// `positions`, `judge` (EXP-0008) or `observe` (EXP-0009) on a request string: pure, no engine
/// and no database.
pub async fn run_depth(cmd: &str, input: &str) -> anyhow::Result<String> {
    run_depth_with(cmd, input, algorithm_id()).await
}

/// [`run_depth`] stamped with `id`.
pub async fn run_depth_with(cmd: &str, input: &str, id: &str) -> anyhow::Result<String> {
    match cmd {
        "positions" => {
            to_output(&bench::depth::positions(&parse::<PositionsRequest>(input)?, id).await?)
        }
        "judge" => to_output(&bench::depth::judge(&parse::<JudgeRequest>(input)?, id).await?),
        "observe" => {
            to_output(&bench::observe::observe(&parse::<ObserveRequest>(input)?, id).await?)
        }
        _ => anyhow::bail!("{LAB_USAGE}"),
    }
}

pub async fn run_lab(
    argv: &[String],
    env: &dyn Fn(&str) -> Option<String>,
    print: &dyn Fn(&str),
    print_error: &dyn Fn(&str),
) -> i32 {
    let (cmd, sel) = match select(argv, env) {
        Ok(s) => s,
        Err(e) => {
            print_error(&e);
            return 1;
        }
    };
    let cmd = cmd.as_str();
    if !matches!(
        cmd,
        "analyse"
            | "profile"
            | "rank"
            | "tag-motifs"
            | "trajectory"
            | "timeline"
            | "positions"
            | "evaluate"
            | "judge"
            | "observe"
            | "reference"
    ) {
        print_error(LAB_USAGE);
        return 1;
    }
    let mut input = String::new();
    if let Err(e) = std::io::stdin().read_to_string(&mut input) {
        print_error(&format!("lab: reading stdin: {e}"));
        return 1;
    }
    let out = if cmd == "analyse" {
        let (Some(database_url), Some(stockfish)) = (env("DATABASE_URL"), env("STOCKFISH_PATH"))
        else {
            print_error("DATABASE_URL and STOCKFISH_PATH must be set");
            return 1;
        };
        let opts = AnalyseOptions {
            database_url,
            stockfish: PathBuf::from(stockfish),
        };
        match parse::<AnalyseRequest>(&input)
            .and_then(|req| sel.or_request(req.pipeline.as_ref()).map(|s| (req, s)))
        {
            Ok((req, sel)) => bench::lab::analyse(
                &req,
                &opts,
                &sel.spec,
                &sel.algorithm_id,
                Box::new(|l| eprintln!("lab: {l}")),
            )
            .await
            .and_then(|r| to_output(&r)),
            Err(e) => Err(e),
        }
    } else if cmd == "evaluate" {
        let Some(stockfish) = env("STOCKFISH_PATH") else {
            print_error("STOCKFISH_PATH must be set");
            return 1;
        };
        let opts = EvaluateOptions {
            stockfish: PathBuf::from(stockfish),
            syzygy_path: env("SYZYGY_PATH"),
        };
        match parse::<EvaluateRequest>(&input) {
            Ok(req) => bench::depth::evaluate(&req, &opts, &sel.algorithm_id)
                .await
                .and_then(|r| to_output(&r)),
            Err(e) => Err(e),
        }
    } else if matches!(cmd, "positions" | "judge" | "observe") {
        run_depth_with(cmd, &input, &sel.algorithm_id).await
    } else {
        run_pure_with(cmd, &input, &sel)
    };
    match out {
        Ok(s) => {
            print(s.trim_end_matches('\n'));
            0
        }
        Err(e) => {
            print_error(&format!("lab {cmd}: {e:#}"));
            1
        }
    }
}
