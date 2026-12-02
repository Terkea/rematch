//! Aborting a handler while its paid call's metering write is still in flight (ADR 0061
//! Amendment 1): the write is held on a lock of `ai_usage`, the handler task is aborted, and the
//! lock released. A write awaited inside the handler would be dropped with it.

#![allow(dead_code)]

use std::time::Duration;

use sqlx::{PgPool, Postgres, Transaction};
use tokio::task::JoinHandle;

/// Holds every write to `ai_usage` (reads still pass) until the returned transaction ends.
pub async fn lock_usage(pool: &PgPool) -> Transaction<'static, Postgres> {
    let mut lock = pool.begin().await.unwrap();
    sqlx::query("LOCK TABLE ai_usage IN SHARE MODE")
        .execute(&mut *lock)
        .await
        .unwrap();
    lock
}

/// Waits until a metering insert is blocked on [`lock_usage`]'s lock: the write is in flight.
async fn usage_write_blocked(pool: &PgPool) {
    let blocked = async {
        loop {
            let waiting: bool = sqlx::query_scalar(
                "SELECT EXISTS (SELECT 1 FROM pg_stat_activity \
                 WHERE datname = current_database() \
                 AND wait_event_type = 'Lock' AND query LIKE 'INSERT INTO ai_usage%')",
            )
            .fetch_one(pool)
            .await
            .unwrap();
            if waiting {
                return;
            }
            tokio::time::sleep(Duration::from_millis(10)).await;
        }
    };
    tokio::time::timeout(Duration::from_secs(20), blocked)
        .await
        .expect("a metering write blocked on the ai_usage lock");
}

/// Aborts `handler` while its metering write is blocked, then releases the lock.
pub async fn abort_mid_write<T: std::fmt::Debug>(
    pool: &PgPool,
    lock: Transaction<'static, Postgres>,
    handler: JoinHandle<T>,
) {
    usage_write_blocked(pool).await;
    handler.abort();
    let e = handler.await.expect_err("the handler was aborted");
    assert!(e.is_cancelled(), "{e:?}");
    lock.rollback().await.unwrap();
}

/// Waits (up to 10 s) until `count` reaches `want`, then checks it stays there briefly.
pub async fn settles_at<F, Fut>(want: usize, count: F)
where
    F: Fn() -> Fut,
    Fut: std::future::Future<Output = usize>,
{
    let reached = async {
        loop {
            if count().await >= want {
                return;
            }
            tokio::time::sleep(Duration::from_millis(10)).await;
        }
    };
    let ok = tokio::time::timeout(Duration::from_secs(10), reached).await;
    let got = count().await;
    assert!(
        ok.is_ok(),
        "the metered rows never reached {want} (got {got})"
    );
    tokio::time::sleep(Duration::from_millis(200)).await;
    assert_eq!(count().await, want, "metered exactly once");
}
