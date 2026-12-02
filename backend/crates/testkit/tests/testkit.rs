use std::time::Duration;

use sqlx::PgPool;

#[test]
fn fixture_reads_backend_fixtures() {
    let pgn = testkit::fixture("pgn/scholars-mate.pgn");
    assert!(pgn.contains("Qxf7#"), "{pgn}");
}

#[test]
fn stockfish_is_configured_in_docker() {
    if testkit::in_docker() {
        let path = testkit::stockfish().expect("STOCKFISH_PATH");
        assert!(path.exists(), "{} does not exist", path.display());
    }
}

#[tokio::test]
async fn wait_for_returns_the_first_some() {
    let mut calls = 0;
    let got = testkit::wait_for(
        "third call",
        Duration::from_secs(5),
        Duration::from_millis(1),
        || {
            calls += 1;
            let n = calls;
            async move { (n >= 3).then_some(n) }
        },
    )
    .await;
    assert_eq!(got, 3);
}

#[tokio::test]
#[should_panic(expected = "timed out waiting for never")]
async fn wait_for_panics_on_timeout() {
    testkit::wait_for::<(), _, _>(
        "never",
        Duration::from_millis(20),
        Duration::from_millis(5),
        || async { None },
    )
    .await;
}

#[sqlx::test(migrator = "db::MIGRATOR")]
async fn seeds_an_account_and_a_game(pool: PgPool) {
    let account = testkit::insert_account(&pool, "lichess", "Hero").await;
    let (username, display): (String, String) =
        sqlx::query_as("SELECT username, display_name FROM linked_accounts WHERE id = $1")
            .bind(account)
            .fetch_one(&pool)
            .await
            .unwrap();
    assert_eq!((username.as_str(), display.as_str()), ("hero", "Hero"));

    let game = testkit::insert_game(
        &pool,
        account,
        testkit::GameSeed {
            pending_since_ago: Some(Duration::from_secs(3600)),
            ..Default::default()
        },
    )
    .await;
    let (platform, time_class, status, old): (String, String, String, bool) = sqlx::query_as(
        "SELECT platform::text, time_class::text, analysis_status::text, \
           pending_since < now() - interval '59 minutes' FROM games WHERE id = $1",
    )
    .bind(game)
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(
        (platform.as_str(), time_class.as_str(), status.as_str(), old),
        ("lichess", "blitz", "pending", true)
    );
}

/// The lock-wait probes in other crates' tests scope `pg_stat_activity` to
/// `datname = current_database()`, because `#[sqlx::test]` runs tests concurrently, one database
/// each, in one cluster. A query blocked on a lock in another database must not satisfy them.
#[sqlx::test(migrator = "db::MIGRATOR")]
async fn lock_probe_ignores_a_blocked_query_in_another_database(pool: PgPool) {
    use sqlx::{ConnectOptions, Connection, Executor};

    const PROBE: &str = "SELECT count(*) FROM pg_stat_activity \
         WHERE wait_event_type = 'Lock' AND query LIKE '%probe_other_t%'";
    let other = format!("probe_other_{}", uuid::Uuid::new_v4().simple());
    pool.execute(sqlx::AssertSqlSafe(format!("CREATE DATABASE {other}")))
        .await
        .unwrap();
    let opts = pool.connect_options().as_ref().clone().database(&other);
    let mut holder = opts.connect().await.unwrap();
    holder
        .execute("CREATE TABLE probe_other_t (id int PRIMARY KEY)")
        .await
        .unwrap();
    holder
        .execute("INSERT INTO probe_other_t VALUES (1)")
        .await
        .unwrap();
    let mut tx = holder.begin().await.unwrap();
    tx.execute("LOCK TABLE probe_other_t IN ACCESS EXCLUSIVE MODE")
        .await
        .unwrap();
    let mut blocked = opts.connect().await.unwrap();
    let waiter = tokio::spawn(async move {
        let _ = blocked.execute("SELECT * FROM probe_other_t").await;
    });

    let unscoped = format!("{PROBE} AND datname <> current_database()");
    testkit::wait_for(
        "the other database's query to block",
        Duration::from_secs(10),
        Duration::from_millis(20),
        || async {
            let n: i64 = sqlx::query_scalar(sqlx::AssertSqlSafe(unscoped.clone()))
                .fetch_one(&pool)
                .await
                .unwrap();
            (n > 0).then_some(())
        },
    )
    .await;
    // Unscoped, the probe would be satisfied by the other database's waiter.
    let unscoped_all: i64 = sqlx::query_scalar(PROBE).fetch_one(&pool).await.unwrap();
    assert_eq!(unscoped_all, 1);
    // Scoped to this test's database, it is not.
    let scoped: i64 = sqlx::query_scalar(sqlx::AssertSqlSafe(format!(
        "{PROBE} AND datname = current_database()"
    )))
    .fetch_one(&pool)
    .await
    .unwrap();
    assert_eq!(scoped, 0);

    tx.rollback().await.unwrap();
    waiter.await.unwrap();
    holder.close().await.unwrap();
    pool.execute(sqlx::AssertSqlSafe(format!(
        "DROP DATABASE {other} WITH (FORCE)"
    )))
    .await
    .unwrap();
}
