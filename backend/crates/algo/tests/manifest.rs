//! The CI guard's Rust half (ADR 0104, issue #50): the committed `algorithm/manifest.json` must be
//! exactly what the code builds. Regenerate with `cargo run -p cli -- algo manifest --write`.

use algo::{MANIFEST_PATH, Manifest, build, diff, repo_root};

fn committed() -> (String, Manifest) {
    let text = std::fs::read_to_string(repo_root().join(MANIFEST_PATH)).expect("manifest.json");
    let m = Manifest::from_value(&serde_json::from_str(&text).expect("valid JSON"))
        .expect("id matches content");
    (text, m)
}

#[test]
fn the_committed_manifest_matches_the_code() {
    let built = build(&repo_root()).expect("manifest builds");
    let (text, m) = committed();
    let changes = diff::render(&diff::diff(&m.to_value(), &built.to_value()));
    assert!(
        changes.is_empty(),
        "algorithm/manifest.json differs from the code (committed -> code):\n  {}\n\
         Run `cargo run -p cli -- algo manifest --write`, bump algo::VERSION by the policy and \
         add an algorithm/CHANGELOG.md entry.",
        changes.join("\n  ")
    );
    assert_eq!(
        text,
        built.to_pretty(),
        "manifest.json is not in its generated form"
    );
}

#[test]
fn common_reads_the_same_id_as_the_code_builds() {
    let built = build(&repo_root()).expect("manifest builds");
    assert_eq!(common::algorithm::id(), built.id());
    assert_eq!(common::algorithm::manifest(), built.to_pretty());
}

#[test]
fn the_manifest_names_the_engine_settings_and_the_new_versions() {
    let m = build(&repo_root()).expect("manifest builds");
    let c = &m.components;
    assert_eq!(c["facts"]["engine_protocol"], engine::ANALYSIS_PROTOCOL);
    // EXP-0008 (ADR 0113): the main search at 1 million nodes, the MultiPV probe kept at 300,000.
    assert_eq!(c["facts"]["engine_protocol"], "sf19-n1m-v1");
    assert_eq!(c["facts"]["engine_nodes"], 1_000_000);
    assert_eq!(c["facts"]["enrichment"]["multipv_nodes"], 300_000);
    assert_eq!(
        c["facts"]["enrichment"]["multipv_protocol"],
        "sf19-n300k-mpv3-v1"
    );
    assert_eq!(c["facts"]["engine_options"]["threads"], 1);
    assert_eq!(c["facts"]["engine_options"]["hash_mb"], 16);
    assert_eq!(c["facts"]["stockfish"]["release"], "sf_19");
    assert_eq!(
        c["facts"]["stockfish"]["sha256"],
        "9defc0d4e55d49c65a6d042f3e571a39fcea499ade6dbe741b53b8c65e03611f"
    );
    assert_eq!(c["recommendation"]["ranking_version"], "rank-v2");
    assert_eq!(c["recommendation"]["trainer_version"], "trainer-v1");
    assert_eq!(c["recommendation"]["focus_version"], "focus-v2");
    assert_eq!(c["facts"]["maia"]["package"], "maia2==0.11.0");
    assert_eq!(c["facts"]["phase_metrics_version"], 3);
}

#[test]
fn the_changelog_has_an_entry_for_the_committed_id() {
    let (_, m) = committed();
    let log = std::fs::read_to_string(repo_root().join("algorithm/CHANGELOG.md")).unwrap();
    assert!(
        log.lines().any(|l| l == format!("## {}", m.id())),
        "algorithm/CHANGELOG.md has no `## {}` heading",
        m.id()
    );
}

/// ADR 0120: the manifest embeds the champion's pipeline spec, in the same form as the committed
/// `algorithm/pipelines/champion.json`.
#[test]
fn the_manifest_embeds_the_champion_pipeline() {
    use algo::{CHAMPION_PIPELINE_PATH, pipeline_pretty, pipeline_value};
    use profile_core::pipeline::PipelineSpec;
    let built = build(&repo_root()).expect("manifest builds");
    let champion = PipelineSpec::champion();
    assert_eq!(
        built.components["pipeline"],
        pipeline_value(&champion).unwrap()
    );
    let file = std::fs::read_to_string(repo_root().join(CHAMPION_PIPELINE_PATH))
        .expect("algorithm/pipelines/champion.json");
    assert_eq!(
        file,
        pipeline_pretty(&champion).unwrap(),
        "champion.json differs; run `cargo run -p cli -- algo manifest --write`"
    );
    let parsed: PipelineSpec = serde_json::from_str(&file).unwrap();
    assert_eq!(parsed, champion);
}

/// `with_spec` gives each spec its own id, and the champion the build's own.
#[test]
fn with_spec_gives_each_spec_its_own_id() {
    use algo::with_spec;
    use profile_core::pipeline::{FlagRule, PipelineSpec};
    use profile_core::stats::variant::PriorRule;
    let built = build(&repo_root()).expect("manifest builds");
    let champion = with_spec(&built, &PipelineSpec::champion()).unwrap();
    assert_eq!(champion, built);
    assert_eq!(champion.id(), built.id());
    let algo1 = PipelineSpec {
        name: "algo-1".to_owned(),
        prior: PriorRule::ALGO_1,
        ..PipelineSpec::champion()
    };
    let stricter = PipelineSpec {
        flag: FlagRule::PerKey {
            level: 0.9,
            min_excess: 0.02,
        },
        ..PipelineSpec::champion()
    };
    let ids = [
        built.id(),
        with_spec(&built, &algo1).unwrap().id(),
        with_spec(&built, &stricter).unwrap().id(),
    ];
    assert_eq!(
        ids.iter().collect::<std::collections::BTreeSet<_>>().len(),
        3,
        "{ids:?}"
    );
    // Same version, same everything else: only the pipeline moved.
    let other = with_spec(&built, &algo1).unwrap();
    assert_eq!(other.version, built.version);
    let changes = algo::diff::diff(&built.to_value(), &other.to_value());
    assert!(
        changes
            .iter()
            .all(|c| c.path.starts_with("components.pipeline.") || c.path == "id"),
        "{:?}",
        diff::render(&changes)
    );
    // The id is a pure function of the spec.
    assert_eq!(
        with_spec(&built, &algo1).unwrap().id(),
        with_spec(&built, &algo1).unwrap().id()
    );
    let bad = PipelineSpec {
        flag: FlagRule::PerKey {
            level: 1.5,
            min_excess: 0.02,
        },
        ..PipelineSpec::champion()
    };
    assert!(with_spec(&built, &bad).is_err());
}
