//! A forced shutdown waits for the paid-call metering writes its aborted handlers left in
//! flight before it closes the database pool (ADR 0061 Amendment 1). The worker runs on its own
//! runtime, dropped when the shutdown returns, as the process exit does: a write the shutdown
//! did not wait for dies with it.

use std::sync::Arc;
use std::time::Duration;

use ai::client::fake::{FakeAiClient, FakeScript, FakeStructured};
use ai::client::port::AiUsage;
use ai::db::runs::{ReportTrigger, RunStatus, get_run};
use ai::entitlements::{Entitlements, Plan};
use ai::input::types::TimeClass;
use ai::jobs::budget::{BudgetConfig, MeterWrites, PricingTable};
use ai::jobs::providers::CoachingInputProvider;
use ai::jobs::report_job::{GenerateReportHandler, HEARTBEAT_EVERY, ReportDeps, request_report};
use futures::FutureExt;
use futures::future::BoxFuture;
use queue::queue::Queue;
use queue::runner::{Runner, RunnerConfig};
use serde_json::Value;
use sqlx::PgPool;
use sqlx::postgres::{PgConnectOptions, PgPoolOptions};
use time::OffsetDateTime;
use uuid::Uuid;
use worker::shutdown::{Closable, ShutdownHandles, ShutdownOptions, shutdown};

/// The input tokens that mark the paid call in `ai_usage`.
const MARK: u64 = 7_777;

struct Fixture;

impl CoachingInputProvider for Fixture {
    fn coaching_input<'a>(
        &'a self,
        _account_id: Uuid,
        _tc: TimeClass,
    ) -> BoxFuture<'a, anyhow::Result<Option<Value>>> {
        async { Ok(Some(ai::testing::load_fixture("b2-rapid"))) }.boxed()
    }
}

struct Pro;

impl Entitlements for Pro {
    fn plan<'a>(&'a self, _account_id: Uuid) -> BoxFuture<'a, Plan> {
        async { Plan::Pro }.boxed()
    }
    fn budget_scope<'a>(&'a self, account_id: Uuid) -> BoxFuture<'a, Vec<Uuid>> {
        async move { vec![account_id] }.boxed()
    }
}

struct Noop;

impl Closable for Noop {
    fn close(&self) -> BoxFuture<'_, anyhow::Result<()>> {
        async { Ok(()) }.boxed()
    }
}

/// Every call is a paid refusal (marked), so overview's attempt 1 is paid and needs a repair.
fn paid_refusals() -> FakeAiClient {
    FakeAiClient::new(FakeScript {
        structured: Some(Box::new(|_, _| {
            Ok(FakeStructured {
                text: Some(String::new()),
                stop_reason: Some("refusal".to_owned()),
                usage: AiUsage {
                    input_tokens: MARK,
                    output_tokens: 0,
                    cache_creation_tokens: 0,
                    cache_read_tokens: 0,
                },
                ..FakeStructured::default()
            })
        })),
        ..FakeScript::default()
    })
}

async fn marked_rows(pool: &PgPool, account_id: Uuid) -> i64 {
    sqlx::query_scalar("SELECT count(*) FROM ai_usage WHERE account_id = $1 AND input_tokens = $2")
        .bind(account_id)
        .bind(MARK as i32)
        .fetch_one(pool)
        .await
        .unwrap()
}

async fn wait_for(what: &str, mut ready: impl FnMut() -> BoxFuture<'static, bool>) {
    let poll = async {
        while !ready().await {
            tokio::time::sleep(Duration::from_millis(10)).await;
        }
    };
    tokio::time::timeout(Duration::from_secs(20), poll)
        .await
        .unwrap_or_else(|_| panic!("timed out waiting for {what}"));
}

#[sqlx::test(migrator = "db::MIGRATOR")]
async fn a_forced_shutdown_waits_for_the_metering_write_it_left_in_flight(
    pool_opts: PgPoolOptions,
    opts: PgConnectOptions,
) {
    let pool: PgPool = pool_opts.connect_with(opts.clone()).await.unwrap();
    let a = testkit::insert_account(&pool, "chesscom", "meterexit").await;
    let run = request_report(
        &pool,
        &Queue::new(pool.clone()),
        a,
        TimeClass::Rapid,
        ReportTrigger::Onboarding,
        Plan::Pro,
    )
    .await
    .unwrap();

    // Hold every write to `ai_usage`: the paid call's metering write blocks, and the handler
    // with it, until the shutdown has forced the handler out.
    let mut lock = pool.begin().await.unwrap();
    sqlx::query("LOCK TABLE ai_usage IN SHARE MODE")
        .execute(&mut *lock)
        .await
        .unwrap();

    let writes = MeterWrites::default();
    let (go_tx, go_rx) = tokio::sync::oneshot::channel::<()>();
    let worker = std::thread::spawn({
        let writes = writes.clone();
        move || {
            let rt = tokio::runtime::Builder::new_current_thread()
                .enable_all()
                .build()
                .unwrap();
            let code = rt.block_on(async move {
                let db = PgPoolOptions::new()
                    .max_connections(5)
                    .connect_with(opts)
                    .await
                    .unwrap();
                let deps = ReportDeps {
                    pool: db.clone(),
                    queue: Queue::new(db.clone()),
                    ai: Some(Arc::new(paid_refusals())),
                    inputs: Arc::new(Fixture),
                    entitlements: Arc::new(Pro),
                    budgets: BudgetConfig::default(),
                    pricing: Arc::new(PricingTable::seed()),
                    now: Arc::new(OffsetDateTime::now_utc),
                    heartbeat_every: HEARTBEAT_EVERY,
                    meter_writes: writes.clone(),
                };
                let runner = Runner::spawn(
                    Queue::new(db.clone()),
                    Arc::new(GenerateReportHandler(deps)),
                    RunnerConfig {
                        lease: Duration::from_secs(30),
                        ..RunnerConfig::fast_for_tests()
                    },
                );
                go_rx.await.unwrap();
                let handles = ShutdownHandles {
                    runners: vec![Box::new(runner)],
                    engines: Box::new(Noop),
                    db: Box::new(db),
                    meter_writes: writes,
                };
                shutdown(handles, ShutdownOptions::with_grace(Duration::from_secs(2))).await
            });
            // The process exit: whatever is still running dies here.
            drop(rt);
            code
        }
    });

    wait_for("the metering write to block on the lock", || {
        let pool = pool.clone();
        async move {
            sqlx::query_scalar::<_, bool>(
                "SELECT EXISTS (SELECT 1 FROM pg_stat_activity \
                 WHERE datname = current_database() \
                 AND wait_event_type = 'Lock' AND query LIKE 'INSERT INTO ai_usage%')",
            )
            .fetch_one(&pool)
            .await
            .unwrap()
        }
        .boxed()
    })
    .await;
    go_tx.send(()).unwrap();

    // Release the lock once the shutdown waits for the write, or once it is over (then the
    // write died with the worker's runtime).
    wait_for("the shutdown to wait for the write, or to end", || {
        let (writes, done) = (writes.clone(), worker.is_finished());
        async move { done || writes.is_awaited() }.boxed()
    })
    .await;
    lock.rollback().await.unwrap();
    let code = tokio::task::spawn_blocking(move || worker.join().unwrap())
        .await
        .unwrap();

    assert_eq!(
        marked_rows(&pool, a).await,
        1,
        "the paid call is metered once"
    );
    assert_eq!(code, 0, "nothing was left unmetered");
    let mut c = pool.acquire().await.unwrap();
    let r = get_run(&mut c, run).await.unwrap().unwrap();
    assert_eq!(
        r.status,
        RunStatus::Queued,
        "the forced run was handed back"
    );
}
