//! The build-profile job (R2 Task 33, TS M2 Task 25): estimates, timeline rows, KPI and area
//! snapshots, events, the follow-up build and the schedule enqueue.

mod common {
    pub mod seed;
}

use std::collections::BTreeSet;
use std::sync::Arc;
use std::time::Duration;

use common::seed::{
    BUILD_CONNECTIONS, PROTOCOL, SEED_NOW, SEED_WEEKS, SeedOptions, build_pool,
    insert_analysed_game, insert_unanalysed_game, seed, seed_metrics, seed_now,
};
use profile::build_profile::{
    BUILD_PROFILE_STAGES, BuildProfileDeps, BuildProfileHandler, BuildProfileSummary,
    handle_build_profile,
};
use profile::hook_impl::enqueue_build_profile;
use profile_core::types::WeaknessKey;
use queue::queue::Queue;
use queue::runner::{Handler, JobContext};
use queue::{
    BuildProfilePayload, EnqueueOptions, KIND_BUILD_PROFILE, KIND_SCHEDULE, profile_key,
    schedule_key,
};
use serde_json::{Value, json};
use sqlx::PgPool;
use time::macros::datetime;
use tokio_util::sync::CancellationToken;
use uuid::Uuid;

const TEST_TIMEOUT: Duration = Duration::from_secs(120);

async fn within<T>(what: &str, fut: impl std::future::Future<Output = T>) -> T {
    tokio::time::timeout(TEST_TIMEOUT, fut)
        .await
        .unwrap_or_else(|_| panic!("timed out after {TEST_TIMEOUT:?} waiting for {what}"))
}

fn deps(pool: &PgPool) -> BuildProfileDeps {
    BuildProfileDeps {
        pool: pool.clone(),
        queue: Queue::new(pool.clone()),
        now: seed_now,
        benchmark: profile::peer_benchmark::BenchmarkSource::LichessBands,
        pipeline: profile::build_profile::PipelineSpec::champion(),
    }
}

fn payload(account_id: Uuid) -> BuildProfilePayload {
    BuildProfilePayload {
        account_id,
        time_class: "blitz".to_owned(),
    }
}

/// One build, on a pool of its own ([`build_pool`]).
async fn build(pool: &PgPool, account_id: Uuid) -> BuildProfileSummary {
    let own = build_pool(pool, 1).await;
    let summary = within(
        "build-profile",
        handle_build_profile(&deps(&own), payload(account_id)),
    )
    .await
    .expect("build-profile");
    own.close().await;
    summary
}

async fn count(pool: &PgPool, sql: &'static str, account_id: Uuid) -> i64 {
    sqlx::query_scalar(sql)
        .bind(account_id)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn snapshot_rows(pool: &PgPool, a: Uuid) -> i64 {
    count(
        pool,
        "SELECT count(*) FROM kpi_snapshot WHERE account_id = $1",
        a,
    )
    .await
}

async fn history_rows(pool: &PgPool, a: Uuid) -> i64 {
    count(
        pool,
        "SELECT count(*) FROM weakness_state_history WHERE account_id = $1",
        a,
    )
    .await
}

async fn events(pool: &PgPool, a: Uuid, ty: &str) -> Vec<Value> {
    sqlx::query_scalar(
        "SELECT payload FROM user_events WHERE account_id = $1 AND type = $2 ORDER BY id",
    )
    .bind(a)
    .bind(ty)
    .fetch_all(pool)
    .await
    .unwrap()
}

async fn live_jobs(pool: &PgPool, kind: &str, key: &str) -> i64 {
    sqlx::query_scalar(
        "SELECT count(*) FROM jobs WHERE kind = $1 AND dedupe_key = $2 \
         AND state IN ('queued', 'running', 'paused')",
    )
    .bind(kind)
    .bind(key)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn live_builds(pool: &PgPool, a: Uuid) -> i64 {
    live_jobs(pool, KIND_BUILD_PROFILE, &profile_key(a, "blitz")).await
}

fn binomial_keys() -> Vec<&'static str> {
    WeaknessKey::ALL
        .iter()
        .filter(|k| k.is_binomial())
        .map(|k| k.as_str())
        .collect()
}

// ---------------------------------------------------------------------------------------------
// TS M2 Task 25 cases

#[sqlx::test(migrator = "db::MIGRATOR")]
async fn one_estimate_per_binomial_key_and_w1_is_active(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    let summary = build(&pool, s.account_id).await;

    let keys: Vec<String> = sqlx::query_scalar(
        "SELECT series_key FROM weakness_estimates WHERE account_id = $1 \
         AND time_class = 'blitz' AND side = 'both' ORDER BY series_key",
    )
    .bind(s.account_id)
    .fetch_all(&pool)
    .await
    .unwrap();
    let mut expected: Vec<String> = binomial_keys().into_iter().map(String::from).collect();
    expected.sort();
    assert_eq!(keys, expected);
    // One row per key and side.
    assert_eq!(summary.estimates, 3 * expected.len());

    let (confidence, state, k_unweighted, n_unweighted, band_median): (
        f64,
        String,
        f64,
        i32,
        Option<f64>,
    ) = sqlx::query_as(
        "SELECT confidence, state::text, k_unweighted, n_unweighted, band_median \
         FROM weakness_estimates WHERE account_id = $1 AND series_key = 'W1' \
         AND side = 'both'",
    )
    .bind(s.account_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert!(confidence > 0.7, "W1 confidence {confidence}");
    assert_eq!(state, "active");
    assert_eq!((k_unweighted, n_unweighted), (80.0, 2000));
    assert!(band_median.is_some());
}

#[sqlx::test(migrator = "db::MIGRATOR")]
async fn snapshots_cover_last50_and_both_seed_weeks(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    let summary = build(&pool, s.account_id).await;

    let windows: Vec<String> = sqlx::query_scalar(
        "SELECT DISTINCT window_key FROM kpi_snapshot WHERE account_id = $1 ORDER BY 1",
    )
    .bind(s.account_id)
    .fetch_all(&pool)
    .await
    .unwrap();
    let mut expected = vec!["last50".to_owned()];
    expected.extend(SEED_WEEKS.iter().map(|w| (*w).to_owned()));
    expected.sort();
    assert_eq!(windows, expected);
    assert_eq!(
        usize::try_from(snapshot_rows(&pool, s.account_id).await).unwrap(),
        summary.snapshots
    );
    // Area scores are `area:<area>` snapshots, one per area and window.
    let areas = count(
        &pool,
        "SELECT count(*) FROM kpi_snapshot WHERE account_id = $1 AND metric LIKE 'area:%' \
         AND side = 'both'",
        s.account_id,
    )
    .await;
    assert_eq!(areas, 7 * 3);
    let (kind, n): (String, i32) = sqlx::query_as(
        "SELECT window_kind::text, n FROM kpi_snapshot WHERE account_id = $1 \
         AND metric = 'blunders_per_game' AND window_key = 'last50' AND side = 'both'",
    )
    .bind(s.account_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!((kind.as_str(), n), ("last_n", 40));
}

#[sqlx::test(migrator = "db::MIGRATOR")]
async fn events_six_profile_updated_and_w1_changed(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    build(&pool, s.account_id).await;

    let updated = events(&pool, s.account_id, "profile.updated").await;
    let areas: BTreeSet<String> = updated
        .iter()
        .map(|p| p["area"].as_str().unwrap().to_owned())
        .collect();
    // Mindset has no benchmark, so no change event.
    assert_eq!(updated.len(), 6, "{updated:?}");
    assert!(!areas.contains("mindset"));
    assert_eq!(areas.len(), 6);
    for p in &updated {
        let mut keys: Vec<&str> = p.as_object().unwrap().keys().map(|k| k.as_str()).collect();
        keys.sort_unstable();
        assert_eq!(keys, ["area", "kpis", "timeClass"]);
        assert_eq!(p["timeClass"], "blitz");
        let kpis = p["kpis"].as_array().unwrap();
        assert!(!kpis.is_empty());
        for k in kpis {
            let mut keys: Vec<&str> = k.as_object().unwrap().keys().map(|k| k.as_str()).collect();
            keys.sort_unstable();
            assert_eq!(keys, ["ciHigh", "ciLow", "metric", "n", "value"]);
        }
    }
    let calc = updated.iter().find(|p| p["area"] == "calculation").unwrap();
    assert!(
        calc["kpis"]
            .as_array()
            .unwrap()
            .iter()
            .any(|k| k["metric"] == "area:calculation"),
        "the area score is part of its event"
    );

    let changed = events(&pool, s.account_id, "weakness.changed").await;
    let w1: Vec<&Value> = changed.iter().filter(|p| p["id"] == "W1").collect();
    assert_eq!(
        w1,
        [&json!({
            "id": "W1",
            "timeClass": "blitz",
            "state": "active",
            "fromState": "not_an_issue",
            "onsetAt": null,
        })]
    );
    // A series' first neutral row (`null -> not_an_issue`) is not a change.
    assert!(
        changed.iter().all(|p| p["state"] != "not_an_issue"),
        "{changed:?}"
    );
}

#[sqlx::test(migrator = "db::MIGRATOR")]
async fn second_identical_run_appends_nothing(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    build(&pool, s.account_id).await;
    let (snaps, hist) = (
        snapshot_rows(&pool, s.account_id).await,
        history_rows(&pool, s.account_id).await,
    );
    let changed = events(&pool, s.account_id, "weakness.changed").await.len();
    let updated = events(&pool, s.account_id, "profile.updated").await.len();
    assert!(hist > 0);

    let again = build(&pool, s.account_id).await;
    assert_eq!(snapshot_rows(&pool, s.account_id).await, snaps);
    assert_eq!(history_rows(&pool, s.account_id).await, hist);
    assert_eq!((again.snapshots, again.transitions), (0, 0));
    assert_eq!(
        events(&pool, s.account_id, "weakness.changed").await.len(),
        changed
    );
    assert_eq!(
        events(&pool, s.account_id, "profile.updated").await.len(),
        updated
    );
    // Nothing was analysed after the build started: no follow-up build.
    assert_eq!(live_builds(&pool, s.account_id).await, 0);
}

#[sqlx::test(migrator = "db::MIGRATOR")]
async fn game_analysed_after_start_reenqueues_exactly_once(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    sqlx::query("UPDATE games SET analysed_at = $2 WHERE id = $1")
        .bind(s.games[39])
        .bind(SEED_NOW + time::Duration::minutes(5))
        .execute(&pool)
        .await
        .unwrap();
    build(&pool, s.account_id).await;
    assert_eq!(live_builds(&pool, s.account_id).await, 1);
    // A second run dedupes on the live follow-up.
    build(&pool, s.account_id).await;
    assert_eq!(live_builds(&pool, s.account_id).await, 1);
}

#[sqlx::test(migrator = "db::MIGRATOR")]
async fn no_reference_build_gives_no_benchmark_and_not_an_issue(pool: PgPool) {
    let s = seed(
        &pool,
        SeedOptions {
            reference: false,
            ..SeedOptions::default()
        },
    )
    .await;
    let summary = build(&pool, s.account_id).await;
    assert_eq!(summary.estimates, 3 * binomial_keys().len());

    type EstimateCols = (String, Option<f64>, Option<f64>, f64, f64, String);
    let rows: Vec<EstimateCols> = sqlx::query_as(
        "SELECT series_key, band_median, percentile, confidence, priority, state::text \
         FROM weakness_estimates WHERE account_id = $1 AND side = 'both'",
    )
    .bind(s.account_id)
    .fetch_all(&pool)
    .await
    .unwrap();
    assert_eq!(rows.len(), binomial_keys().len());
    for (key, median, pct, confidence, priority, state) in &rows {
        assert_eq!((median, pct), (&None, &None), "{key}");
        assert_eq!((*confidence, *priority), (0.0, 0.0), "{key}");
        assert_eq!(state, "not_an_issue", "{key}");
    }
    let states: Vec<String> = sqlx::query_scalar(
        "SELECT DISTINCT to_state::text FROM weakness_state_history WHERE account_id = $1",
    )
    .bind(s.account_id)
    .fetch_all(&pool)
    .await
    .unwrap();
    assert_eq!(states, ["not_an_issue"]);
    assert!(
        events(&pool, s.account_id, "weakness.changed")
            .await
            .is_empty()
    );
}

#[sqlx::test(migrator = "db::MIGRATOR")]
async fn records_build_profile_stage_metrics(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    build(&pool, s.account_id).await;
    let (stages, total): (Value, f64) = sqlx::query_as(
        "SELECT stages, total_ms FROM job_metrics WHERE kind = 'build-profile' \
         AND account_id = $1",
    )
    .bind(s.account_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    let mut keys: Vec<&str> = stages
        .as_object()
        .unwrap()
        .keys()
        .map(|k| k.as_str())
        .collect();
    keys.sort_unstable();
    let mut expected = BUILD_PROFILE_STAGES.to_vec();
    expected.sort_unstable();
    assert_eq!(keys, expected);
    assert_eq!(
        expected,
        [
            "estimates_ms",
            "kpi_ms",
            "load_ms",
            "persist_ms",
            "repertoire_ms",
            "timeline_ms"
        ]
    );
    assert!(total >= 0.0);
    assert!(
        stages
            .as_object()
            .unwrap()
            .values()
            .all(|v| v.as_f64().is_some_and(|x| x >= 0.0))
    );
}

#[sqlx::test(migrator = "db::MIGRATOR")]
async fn build_enqueues_schedule_analysis(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    build(&pool, s.account_id).await;
    assert_eq!(
        live_jobs(&pool, KIND_SCHEDULE, &schedule_key(s.account_id)).await,
        1
    );
}

/// A build holds [`BUILD_CONNECTIONS`] connections at once, the worker's budget per build. With
/// one fewer its second acquire never succeeds: the failure these tests met at random when
/// builds ran on the shared `#[sqlx::test]` pool (see [`build_pool`]).
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn a_build_holds_two_connections_at_once(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    let short = sqlx::postgres::PgPoolOptions::new()
        .max_connections(BUILD_CONNECTIONS - 1)
        .acquire_timeout(Duration::from_secs(1))
        .connect_with((*pool.connect_options()).clone())
        .await
        .unwrap();
    let err = within(
        "build-profile on one connection",
        handle_build_profile(&deps(&short), payload(s.account_id)),
    )
    .await
    .expect_err("a build cannot run on one connection");
    short.close().await;
    assert!(
        format!("{err:?}").contains("pool timed out while waiting for an open connection"),
        "{err:?}"
    );
    // Exactly the budget is enough.
    build(&pool, s.account_id).await;
}

// ---------------------------------------------------------------------------------------------
// Concurrency, follow-ups and the honesty guards

/// Builds of the same account x time class serialise: two at once write what one would, and a
/// third finds nothing new.
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn concurrent_builds_serialise_and_append_no_duplicates(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    let own = build_pool(&pool, 2).await;
    let (d1, d2) = (deps(&own), deps(&own));
    let (a, b) = within("two builds", async {
        tokio::join!(
            handle_build_profile(&d1, payload(s.account_id)),
            handle_build_profile(&d2, payload(s.account_id)),
        )
    })
    .await;
    own.close().await;
    let (a, b) = (a.unwrap(), b.unwrap());
    // One build wrote everything, the other found it written.
    assert_eq!(a.transitions.min(b.transitions), 0, "{a:?} {b:?}");
    assert_eq!(a.snapshots.min(b.snapshots), 0, "{a:?} {b:?}");
    let dup_history = count(
        &pool,
        "SELECT count(*) - count(DISTINCT (series_key, kind, to_state, at_game_id)) \
         FROM weakness_state_history WHERE account_id = $1",
        s.account_id,
    )
    .await;
    assert_eq!(dup_history, 0);
    let dup_snapshots = count(
        &pool,
        "SELECT count(*) - count(DISTINCT (side, metric, window_key)) FROM kpi_snapshot \
         WHERE account_id = $1",
        s.account_id,
    )
    .await;
    assert_eq!(dup_snapshots, 0);
    let third = build(&pool, s.account_id).await;
    assert_eq!((third.snapshots, third.transitions), (0, 0));
    // Exactly one W1 change event over both builds.
    let w1 = events(&pool, s.account_id, "weakness.changed")
        .await
        .into_iter()
        .filter(|p| p["id"] == "W1")
        .count();
    assert_eq!(w1, 1);
}

/// A game committed while the build runs, whose `analysed_at` (its transaction's start) is
/// *before* the build's `started_at`, is still picked up by a follow-up build: the check
/// compares what the build loaded with what is stored, not only timestamps.
/// Installs a trigger that commits a late game (played 2026-11-18, `analysed_at` 13:00, before
/// [`SEED_NOW`]) inside the build's own write transaction, after its loads: the race of a game
/// committing mid-build whose `analysed_at` predates `started_at`.
async fn install_late_game_trigger(pool: &PgPool, account_id: Uuid) {
    let late = insert_unanalysed_game(pool, account_id, datetime!(2026-11-18 12:00 UTC)).await;
    sqlx::raw_sql(sqlx::AssertSqlSafe(format!(
        "CREATE FUNCTION t33_late_game() RETURNS trigger LANGUAGE plpgsql AS $$ \
         BEGIN \
           INSERT INTO game_metrics (game_id, account_id, time_class, played_at, protocol, \
             enrichment_protocol, metrics) \
           VALUES ('{late}', '{account_id}', 'blitz', '2026-11-18T12:00:00Z', '{PROTOCOL}', \
             'enr-v1', '{metrics}'::jsonb) ON CONFLICT (game_id) DO NOTHING; \
           UPDATE games SET analysis_status = 'done', analysed_at = '2026-11-18T13:00:00Z' \
             WHERE id = '{late}'; \
           RETURN NULL; \
         END $$; \
         CREATE TRIGGER t33_late_game AFTER INSERT ON weakness_estimates \
           FOR EACH STATEMENT EXECUTE FUNCTION t33_late_game();",
        metrics = serde_json::to_string(&seed_metrics()).unwrap(),
    )))
    .execute(pool)
    .await
    .unwrap();
}

async fn drop_late_game_trigger(pool: &PgPool) {
    sqlx::raw_sql("DROP TRIGGER t33_late_game ON weakness_estimates")
        .execute(pool)
        .await
        .unwrap();
}

/// A game committed while the build runs, whose `analysed_at` (its transaction's start) is
/// *before* the build's `started_at`, is still picked up by a follow-up build: the check
/// compares what the build loaded with what is stored, not only timestamps.
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn game_committed_mid_build_with_early_analysed_at_gets_a_follow_up(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    install_late_game_trigger(&pool, s.account_id).await;
    build(&pool, s.account_id).await;
    drop_late_game_trigger(&pool).await;
    assert_eq!(
        count(
            &pool,
            "SELECT count(*) FROM game_metrics WHERE account_id = $1",
            s.account_id
        )
        .await,
        41
    );
    assert_eq!(
        live_builds(&pool, s.account_id).await,
        1,
        "the late game must get a follow-up build"
    );
}

/// While a build job runs, its dedupe key would block the hook's enqueue for a game that
/// finishes after the build's final check. The job gives the key up before that check, so the
/// hook's enqueue succeeds even before the runner marks the job done.
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn running_build_job_releases_its_dedupe_key_before_its_final_check(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    let queue = Queue::new(pool.clone());
    let key = profile_key(s.account_id, "blitz");
    queue
        .enqueue(
            KIND_BUILD_PROFILE,
            &serde_json::to_value(payload(s.account_id)).unwrap(),
            EnqueueOptions {
                dedupe_key: Some(key.clone()),
                user_key: Some(s.account_id),
                ..EnqueueOptions::default()
            },
        )
        .await
        .unwrap()
        .unwrap();
    let job = queue
        .dequeue(&[KIND_BUILD_PROFILE], "t33", 1, Duration::from_secs(60))
        .await
        .unwrap()
        .pop()
        .unwrap();
    // While it is running, the hook cannot enqueue.
    assert!(
        !enqueue_build_profile(&queue, s.account_id, chess_core::TimeClass::Blitz)
            .await
            .unwrap()
    );
    let out = run_handler(&pool, &job).await;
    assert!(out.get("snapshots").is_some(), "{out}");
    // The runner has not completed the job yet: it is still running...
    let state: String = sqlx::query_scalar("SELECT state::text FROM jobs WHERE id = $1")
        .bind(job.id)
        .fetch_one(&pool)
        .await
        .unwrap();
    assert_eq!(state, "running");
    // ...but a game finishing now gets its build.
    assert!(
        enqueue_build_profile(&queue, s.account_id, chess_core::TimeClass::Blitz)
            .await
            .unwrap(),
        "the running job still holds {key}"
    );
    assert_eq!(live_jobs(&pool, KIND_BUILD_PROFILE, &key).await, 1);
}

/// Every week with games is checked, not only weeks of games analysed after the last snapshot's
/// time: a game whose analysed_at predates the last snapshot but that the last build never saw
/// still gets its week.
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn week_of_a_game_analysed_before_the_last_snapshot_is_still_snapshotted(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    build(&pool, s.account_id).await;
    let at = datetime!(2026-11-03 10:00 UTC); // 2026-W45
    insert_analysed_game(&pool, s.account_id, at, datetime!(2026-11-03 11:00 UTC)).await;
    let before = snapshot_rows(&pool, s.account_id).await;
    let again = build(&pool, s.account_id).await;
    let w45 = count(
        &pool,
        "SELECT count(*) FROM kpi_snapshot WHERE account_id = $1 AND window_key = '2026-W45'",
        s.account_id,
    )
    .await;
    assert!(w45 > 0, "2026-W45 was never snapshotted");
    assert_eq!(
        usize::try_from(snapshot_rows(&pool, s.account_id).await - before).unwrap(),
        again.snapshots
    );
}

/// A stale-version game_metrics row is no evidence: it changes neither estimates nor snapshots.
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn stale_metrics_rows_are_left_out(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    sqlx::query(
        "UPDATE game_metrics SET metrics = jsonb_set(metrics, '{version}', '1') \
         WHERE game_id = $1",
    )
    .bind(s.games[0])
    .execute(&pool)
    .await
    .unwrap();
    build(&pool, s.account_id).await;
    let n: i32 = sqlx::query_scalar(
        "SELECT n FROM kpi_snapshot WHERE account_id = $1 AND metric = 'blunders_per_game' \
         AND window_key = 'last50' AND side = 'both'",
    )
    .bind(s.account_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(n, 39);
    // Its series point (written with the stale metrics) is left out too.
    let opps: i32 = sqlx::query_scalar(
        "SELECT n_unweighted FROM weakness_estimates WHERE account_id = $1 AND series_key = 'W1' \
         AND side = 'both'",
    )
    .bind(s.account_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(opps, 39 * 50);
}

// ---------------------------------------------------------------------------------------------
// Fix round 1: the handler path, the replayed history and the adjusted-value change

/// Enqueues and claims a keyed build job, as the runner would.
async fn claim_build_job(pool: &PgPool, account_id: Uuid) -> queue::Job {
    let queue = Queue::new(pool.clone());
    queue
        .enqueue(
            KIND_BUILD_PROFILE,
            &serde_json::to_value(payload(account_id)).unwrap(),
            EnqueueOptions {
                dedupe_key: Some(profile_key(account_id, "blitz")),
                user_key: Some(account_id),
                ..EnqueueOptions::default()
            },
        )
        .await
        .unwrap()
        .unwrap();
    queue
        .dequeue(&[KIND_BUILD_PROFILE], "t33", 1, Duration::from_secs(60))
        .await
        .unwrap()
        .pop()
        .unwrap()
}

/// Runs the job through the runner's handler, on a pool of its own ([`build_pool`]).
async fn run_handler(pool: &PgPool, job: &queue::Job) -> Value {
    let own = build_pool(pool, 1).await;
    let handler = BuildProfileHandler(Arc::new(deps(&own)));
    let out = within(
        "handler",
        handler.handle(
            job.clone(),
            JobContext {
                cancel: CancellationToken::new(),
            },
        ),
    )
    .await
    .expect("handler");
    drop(handler);
    own.close().await;
    out
}

/// Keyed build jobs still queued (the follow-up), not the running job itself.
async fn queued_keyed_builds(pool: &PgPool, a: Uuid) -> i64 {
    sqlx::query_scalar(
        "SELECT count(*) FROM jobs WHERE kind = $1 AND dedupe_key = $2 AND state = 'queued'",
    )
    .bind(KIND_BUILD_PROFILE)
    .bind(profile_key(a, "blitz"))
    .fetch_one(pool)
    .await
    .unwrap()
}

/// Through the runner's handler: the job releases its key *before* it enqueues the follow-up,
/// or the follow-up would dedupe against the job itself and be lost.
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn handler_game_analysed_after_start_leaves_one_queued_follow_up(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    sqlx::query("UPDATE games SET analysed_at = $2 WHERE id = $1")
        .bind(s.games[39])
        .bind(SEED_NOW + time::Duration::minutes(5))
        .execute(&pool)
        .await
        .unwrap();
    let job = claim_build_job(&pool, s.account_id).await;
    run_handler(&pool, &job).await;
    assert_eq!(queued_keyed_builds(&pool, s.account_id).await, 1);
}

#[sqlx::test(migrator = "db::MIGRATOR")]
async fn handler_game_committed_mid_build_leaves_one_queued_follow_up(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    install_late_game_trigger(&pool, s.account_id).await;
    let job = claim_build_job(&pool, s.account_id).await;
    run_handler(&pool, &job).await;
    drop_late_game_trigger(&pool).await;
    assert_eq!(queued_keyed_builds(&pool, s.account_id).await, 1);
}

#[sqlx::test(migrator = "db::MIGRATOR")]
async fn handler_without_changes_leaves_no_follow_up(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    let job = claim_build_job(&pool, s.account_id).await;
    run_handler(&pool, &job).await;
    assert_eq!(queued_keyed_builds(&pool, s.account_id).await, 0);
}

type HistoryRow = (String, String, Option<String>, String, Option<Uuid>);

async fn history(pool: &PgPool, a: Uuid) -> Vec<HistoryRow> {
    sqlx::query_as(
        "SELECT series_key, kind::text, from_state::text, to_state::text, at_game_id \
         FROM weakness_state_history WHERE account_id = $1 \
         ORDER BY series_key, at_played_at, id",
    )
    .bind(a)
    .fetch_all(pool)
    .await
    .unwrap()
}

/// Older games analysed after the profile was built (the scheduler's P2 backfill) move the
/// replay's rows to other games. History is the current replay: each series keeps exactly one
/// first (`from NULL`) row, its transitions chain, and an unchanged current state publishes no
/// event.
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn backfilled_older_games_keep_one_consistent_history(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    build(&pool, s.account_id).await;
    let w1_events = |evs: Vec<Value>| evs.into_iter().filter(|p| p["id"] == "W1").count();
    assert_eq!(
        w1_events(events(&pool, s.account_id, "weakness.changed").await),
        1
    );
    // 20 older games (2026-W44/45), analysed after the first build but before SEED_NOW.
    for i in 0..20 {
        let at = datetime!(2026-10-28 10:00 UTC) + time::Duration::hours(12 * i);
        insert_analysed_game(&pool, s.account_id, at, datetime!(2026-11-19 10:00 UTC)).await;
    }
    build(&pool, s.account_id).await;

    let rows = history(&pool, s.account_id).await;
    let mut firsts: std::collections::BTreeMap<&str, usize> = Default::default();
    for (key, _, from, _, _) in &rows {
        if from.is_none() {
            *firsts.entry(key.as_str()).or_default() += 1;
        }
    }
    assert!(!firsts.is_empty());
    assert!(firsts.values().all(|&n| n == 1), "{rows:#?}");
    // Transitions chain: each row starts where the previous one of its series ended.
    let mut last: std::collections::BTreeMap<&str, &str> = Default::default();
    for (key, kind, from, to, _) in &rows {
        if kind != "transition" {
            continue;
        }
        if let Some(prev) = last.get(key.as_str()) {
            assert_eq!(from.as_deref(), Some(*prev), "{key}: {rows:#?}");
        }
        last.insert(key.as_str(), to.as_str());
    }
    let state: String = sqlx::query_scalar(
        "SELECT state::text FROM weakness_estimates WHERE account_id = $1 AND series_key = 'W1' \
         AND side = 'both'",
    )
    .bind(s.account_id)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(state, "active");
    // W1 was active before and after: no second "W1 became active".
    assert_eq!(
        w1_events(events(&pool, s.account_id, "weakness.changed").await),
        1
    );
    // A third build changes nothing.
    let third = build(&pool, s.account_id).await;
    assert_eq!(third.transitions, 0);
    assert_eq!(history(&pool, s.account_id).await, rows);
}

async fn latest_snapshot_id(pool: &PgPool, a: Uuid, metric: &str) -> i64 {
    sqlx::query_scalar(
        "SELECT max(id) FROM kpi_snapshot WHERE account_id = $1 AND metric = $2 \
         AND window_key = 'last50' AND side = 'both'",
    )
    .bind(a)
    .bind(metric)
    .fetch_one(pool)
    .await
    .unwrap()
}

/// A change of only `value_adjusted` or of the interval (for example after a new reference)
/// is a change: the latest stored row would otherwise stay stale.
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn adjusted_value_or_interval_change_appends_a_row(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    build(&pool, s.account_id).await;
    let adj = latest_snapshot_id(&pool, s.account_id, "weakness:W1").await;
    let ci = latest_snapshot_id(&pool, s.account_id, "blunders_per_game").await;
    let (adjusted, high): (Option<f64>, Option<f64>) = sqlx::query_as(
        "SELECT (SELECT value_adjusted FROM kpi_snapshot WHERE id = $1), \
                (SELECT ci_high FROM kpi_snapshot WHERE id = $2)",
    )
    .bind(adj)
    .bind(ci)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert!(
        adjusted.is_some() && high.is_some(),
        "{adjusted:?} {high:?}"
    );
    sqlx::query("UPDATE kpi_snapshot SET value_adjusted = value_adjusted + 0.25 WHERE id = $1")
        .bind(adj)
        .execute(&pool)
        .await
        .unwrap();
    sqlx::query("UPDATE kpi_snapshot SET ci_high = ci_high + 0.25 WHERE id = $1")
        .bind(ci)
        .execute(&pool)
        .await
        .unwrap();
    let again = build(&pool, s.account_id).await;
    assert_eq!(again.snapshots, 2);
    assert!(latest_snapshot_id(&pool, s.account_id, "weakness:W1").await > adj);
    assert!(latest_snapshot_id(&pool, s.account_id, "blunders_per_game").await > ci);
}

// ---------------------------------------------------------------------------------------------
// Fix round 2: the scope of the history replacement, and series that leave the replay

/// Plants one `weakness_state_history` transition row.
#[allow(clippy::too_many_arguments)]
async fn plant_history_row(
    pool: &PgPool,
    account_id: Uuid,
    tc: &str,
    series_key: &str,
    from: Option<&str>,
    to: &str,
    at_game_id: Option<Uuid>,
    detector_version: &str,
) -> i64 {
    sqlx::query_scalar(
        "INSERT INTO weakness_state_history (account_id, time_class, series_key, kind, \
           from_state, to_state, at_game_id, at_played_at, evidence, detector_version, protocol) \
         VALUES ($1, $2::time_class, $3, 'transition', $4::weakness_state, $5::weakness_state, \
           $6, '2026-11-10T10:00:00Z', '{}'::jsonb, $7, 'sf19-n300k-v1') RETURNING id",
    )
    .bind(account_id)
    .bind(tc)
    .bind(series_key)
    .bind(from)
    .bind(to)
    .bind(at_game_id)
    .bind(detector_version)
    .fetch_one(pool)
    .await
    .unwrap()
}

async fn history_ids(pool: &PgPool) -> BTreeSet<i64> {
    sqlx::query_scalar("SELECT id FROM weakness_state_history")
        .fetch_all(pool)
        .await
        .unwrap()
        .into_iter()
        .collect()
}

/// A build replaces only its own account's, time class's and detector version's history:
/// another account, another time class and an older detector version keep their rows, while
/// an extra copy of one of its own replayed rows is removed.
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn history_replacement_touches_only_its_own_rows(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    let other = testkit::insert_account(&pool, "lichess", "otherplayer").await;
    let game = Some(s.games[0]);
    let current = profile_core::timeline::states::DETECTOR_VERSION;
    let foreign = [
        plant_history_row(&pool, other, "blitz", "W1", None, "active", None, current).await,
        plant_history_row(
            &pool,
            s.account_id,
            "rapid",
            "W1",
            None,
            "active",
            game,
            current,
        )
        .await,
        plant_history_row(
            &pool,
            s.account_id,
            "blitz",
            "W1",
            None,
            "active",
            game,
            "old-detector",
        )
        .await,
    ];
    build(&pool, s.account_id).await;
    // An extra copy of the account's own first W1 row (legacy data from before the lock).
    let copy: i64 = sqlx::query_scalar(
        "INSERT INTO weakness_state_history (account_id, time_class, series_key, kind, \
           from_state, to_state, at_game_id, at_played_at, onset_game_id, evidence, \
           detector_version, protocol) \
         SELECT account_id, time_class, series_key, kind, from_state, to_state, at_game_id, \
           at_played_at, onset_game_id, evidence, detector_version, protocol \
         FROM weakness_state_history WHERE account_id = $1 AND time_class = 'blitz' \
           AND series_key = 'W1' AND from_state IS NULL AND detector_version = $2 \
         ORDER BY id LIMIT 1 RETURNING id",
    )
    .bind(s.account_id)
    .bind(current)
    .fetch_one(&pool)
    .await
    .unwrap();
    build(&pool, s.account_id).await;
    build(&pool, s.account_id).await;

    let ids = history_ids(&pool).await;
    for id in foreign {
        assert!(ids.contains(&id), "row {id} of another scope was deleted");
    }
    assert!(!ids.contains(&copy), "the extra copy {copy} was kept");
    let firsts = count(
        &pool,
        "SELECT count(*) FROM weakness_state_history WHERE account_id = $1 \
         AND time_class = 'blitz' AND series_key = 'W1' AND from_state IS NULL \
         AND detector_version <> 'old-detector'",
        s.account_id,
    )
    .await;
    assert_eq!(firsts, 1);
}

/// A non-weakness series that leaves the replay (its games went stale or were deleted) is no
/// longer tracked: its rows go, and one event says it is `not_an_issue` now.
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn series_leaving_the_replay_announces_not_an_issue_once(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    let current = profile_core::timeline::states::DETECTOR_VERSION;
    let planted = plant_history_row(
        &pool,
        s.account_id,
        "blitz",
        "endgame:rook",
        None,
        "active",
        Some(s.games[0]),
        current,
    )
    .await;
    build(&pool, s.account_id).await;
    assert!(!history_ids(&pool).await.contains(&planted));
    let rook = |evs: Vec<Value>| -> Vec<Value> {
        evs.into_iter()
            .filter(|p| p["id"] == "endgame:rook")
            .collect()
    };
    assert_eq!(
        rook(events(&pool, s.account_id, "weakness.changed").await),
        [json!({
            "id": "endgame:rook",
            "timeClass": "blitz",
            "state": "not_an_issue",
            "fromState": "active",
            "onsetAt": null,
        })]
    );
    build(&pool, s.account_id).await;
    assert_eq!(
        rook(events(&pool, s.account_id, "weakness.changed").await).len(),
        1
    );
}

/// After a detector version bump, a series whose state is unchanged is not announced again:
/// for a replayed series without current-version rows, the stored state falls back to the
/// latest row of any version.
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn detector_bump_does_not_reannounce_an_unchanged_series(pool: PgPool) {
    let s = seed(
        &pool,
        SeedOptions {
            reference: false,
            ..SeedOptions::default()
        },
    )
    .await;
    // A referenced non-weakness series: missed forks at 0.04 against a band median of 0.02.
    let mut fork = common::seed::w1_stat();
    fork.metric = profile_core::types::MetricId::MotifMissRate(profile_core::types::MotifTag::Fork);
    common::seed::insert_reference(&pool, &[common::seed::w1_stat(), fork]).await;
    sqlx::query(
        "INSERT INTO weakness_series_point (account_id, time_class, series_key, game_id, \
           played_at, events, opportunities, epl, protocol) \
         SELECT account_id, time_class, 'motif.missed:fork', game_id, played_at, events, \
           opportunities, epl, protocol \
         FROM weakness_series_point WHERE account_id = $1 AND series_key = 'W1'",
    )
    .bind(s.account_id)
    .execute(&pool)
    .await
    .unwrap();
    // The older detector already said the series is active.
    plant_history_row(
        &pool,
        s.account_id,
        "blitz",
        "motif.missed:fork",
        None,
        "active",
        Some(s.games[0]),
        "old-detector",
    )
    .await;
    build(&pool, s.account_id).await;
    let current: Vec<String> = sqlx::query_scalar(
        "SELECT to_state::text FROM weakness_state_history WHERE account_id = $1 \
         AND series_key = 'motif.missed:fork' AND kind = 'transition' \
         AND detector_version <> 'old-detector' ORDER BY at_played_at, id",
    )
    .bind(s.account_id)
    .fetch_all(&pool)
    .await
    .unwrap();
    assert_eq!(
        current.last().map(String::as_str),
        Some("active"),
        "{current:?}"
    );
    let fork_events = |evs: Vec<Value>| {
        evs.into_iter()
            .filter(|p| p["id"] == "motif.missed:fork")
            .count()
    };
    assert_eq!(
        fork_events(events(&pool, s.account_id, "weakness.changed").await),
        0,
        "active under both detectors: no change to announce"
    );
}

/// `(id, inputVersion column, input.inputVersion, input.basis.analysedGames)` of the account's
/// stored coaching-input snapshots (ADR 0086), oldest first.
async fn coaching_snapshots(pool: &PgPool, a: Uuid) -> Vec<(Uuid, String, Value)> {
    sqlx::query_as(
        "SELECT id, input_version, input FROM coaching_inputs \
         WHERE account_id = $1 AND time_class = 'blitz' ORDER BY seq",
    )
    .bind(a)
    .fetch_all(pool)
    .await
    .unwrap()
}

/// ADR 0086: every build-profile stores the coaching input of the profile it just wrote, so the
/// coach never reads an input older than the profile (finding Q5).
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn every_build_stores_a_current_coaching_input_snapshot(pool: PgPool) {
    let s = seed(&pool, SeedOptions::default()).await;
    build(&pool, s.account_id).await;
    let first = coaching_snapshots(&pool, s.account_id).await;
    assert_eq!(first.len(), 1, "{first:?}");
    let (_, version, input) = &first[0];
    assert_eq!(version, "coaching-input-v3");
    assert_eq!(input["inputVersion"], "coaching-input-v3");
    assert_eq!(input["accountId"], json!(s.account_id));
    let games = input["basis"]["analysedGames"].as_u64().unwrap();
    assert!(input["byColor"].is_object(), "v2 carries the colour split");
    let parsed: profile::coaching_input::CoachingInput =
        serde_json::from_value(input.clone()).expect("the snapshot is a CoachingInput");
    assert_eq!(parsed.validate(), Ok(()));
    // ADR 0105: the snapshot names the algorithm that computed it.
    let algo: Option<String> =
        sqlx::query_scalar("SELECT algorithm_id FROM coaching_inputs WHERE id = $1")
            .bind(first[0].0)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!(algo.as_deref(), Some(::common::algorithm::id()));

    // A newer game, a rebuild: a newer snapshot that counts it.
    insert_analysed_game(
        &pool,
        s.account_id,
        datetime!(2026-11-19 09:00 UTC),
        datetime!(2026-11-19 10:00 UTC),
    )
    .await;
    build(&pool, s.account_id).await;
    let second = coaching_snapshots(&pool, s.account_id).await;
    assert_eq!(second.len(), 2, "{second:?}");
    // The new row is the one the first build did not write. Not the later `created_at`: that is
    // the server's wall clock (`now()`), which can step backwards between the two builds (the
    // Docker VM's clock did, by ~1.9 s, and this test then read the first row as the newer).
    let new: Vec<_> = second.iter().filter(|r| r.0 != first[0].0).collect();
    assert_eq!(new.len(), 1, "{second:?}");
    assert_eq!(
        new[0].2["basis"]["analysedGames"].as_u64().unwrap(),
        games + 1
    );
}

/// An account without analysed games has no input, so a build stores no snapshot.
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn a_build_without_analysed_games_stores_no_snapshot(pool: PgPool) {
    let s = seed(
        &pool,
        SeedOptions {
            games: 0,
            ..SeedOptions::default()
        },
    )
    .await;
    build(&pool, s.account_id).await;
    assert!(coaching_snapshots(&pool, s.account_id).await.is_empty());
}

/// Old snapshots are pruned to the newest [`SNAPSHOTS_KEPT`], except one a stored chat answer
/// used: that answer stays auditable against its own input.
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn pruning_keeps_the_newest_snapshots_and_every_cited_one(pool: PgPool) {
    use profile::coaching::snapshot::{SNAPSHOTS_KEPT, prune_coaching_snapshots};

    let s = seed(
        &pool,
        SeedOptions {
            games: 0,
            ..SeedOptions::default()
        },
    )
    .await;
    let a = s.account_id;
    let mut ids = Vec::new();
    for i in 0..(SNAPSHOTS_KEPT + 3) {
        let id: Uuid = sqlx::query_scalar(
            "INSERT INTO coaching_inputs (account_id, time_class, input_version, generated_at, \
             input, created_at) VALUES ($1, 'blitz', 'coaching-input-v2', $2, '{}', $2) \
             RETURNING id",
        )
        .bind(a)
        .bind(SEED_NOW + time::Duration::minutes(i as i64))
        .fetch_one(&pool)
        .await
        .unwrap();
        ids.push(id);
    }
    // The oldest is cited by an answer.
    let user = testkit::insert_user(&pool, "pruner").await;
    let conv: Uuid = sqlx::query_scalar(
        "INSERT INTO coach_conversations (account_id, user_id, time_class) \
         VALUES ($1, $2, 'blitz') RETURNING id",
    )
    .bind(a)
    .bind(user)
    .fetch_one(&pool)
    .await
    .unwrap();
    sqlx::query(
        "INSERT INTO coach_messages (conversation_id, seq, role, status, coaching_input_id) \
         VALUES ($1, 2, 'assistant', 'done', $2)",
    )
    .bind(conv)
    .bind(ids[0])
    .execute(&pool)
    .await
    .unwrap();

    prune_coaching_snapshots(&pool, a, chess_core::TimeClass::Blitz)
        .await
        .unwrap();
    let left: BTreeSet<Uuid> = coaching_snapshots(&pool, a)
        .await
        .into_iter()
        .map(|(id, _, _)| id)
        .collect();
    let mut want: BTreeSet<Uuid> = ids[ids.len() - SNAPSHOTS_KEPT..].iter().copied().collect();
    want.insert(ids[0]);
    assert_eq!(left, want);
}

/// The wall clock can step backwards, so the snapshot stored last can carry the earliest
/// `created_at`. Pruning keeps the newest by insertion order (`seq`): the last one stays and the
/// first one stored goes.
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn pruning_keeps_the_last_stored_snapshot_when_the_clock_stepped_back(pool: PgPool) {
    use profile::coaching::snapshot::{SNAPSHOTS_KEPT, prune_coaching_snapshots};

    let s = seed(
        &pool,
        SeedOptions {
            games: 0,
            ..SeedOptions::default()
        },
    )
    .await;
    let a = s.account_id;
    let mut ids = Vec::new();
    for i in 0..=SNAPSHOTS_KEPT {
        // The last insert's clock is a minute behind the first one's.
        let at = if i == SNAPSHOTS_KEPT {
            SEED_NOW - time::Duration::minutes(1)
        } else {
            SEED_NOW + time::Duration::minutes(i as i64)
        };
        let id: Uuid = sqlx::query_scalar(
            "INSERT INTO coaching_inputs (account_id, time_class, input_version, generated_at,              input, created_at) VALUES ($1, 'blitz', 'coaching-input-v2', $2, '{}', $2)              RETURNING id",
        )
        .bind(a)
        .bind(at)
        .fetch_one(&pool)
        .await
        .unwrap();
        ids.push(id);
    }
    prune_coaching_snapshots(&pool, a, chess_core::TimeClass::Blitz)
        .await
        .unwrap();
    let left: BTreeSet<Uuid> = coaching_snapshots(&pool, a)
        .await
        .into_iter()
        .map(|(id, _, _)| id)
        .collect();
    assert_eq!(left, ids[1..].iter().copied().collect::<BTreeSet<_>>());
}
