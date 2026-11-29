//! Main-thread counters available only in the Lab audit build.
use std::{cell::Cell, sync::OnceLock};

thread_local! {
    static HOSTS: Cell<u64> = const { Cell::new(0) };
    static ROWS: Cell<u64> = const { Cell::new(0) };
}

fn active() -> bool {
    static FLAG: OnceLock<bool> = OnceLock::new();
    *FLAG.get_or_init(|| std::env::var("RUSTUI_P2_COUNTERS").as_deref() == Ok("1"))
}

pub(crate) fn rendered_host() {
    if active() {
        HOSTS.set(HOSTS.get() + 1);
    }
}
pub(crate) fn rendered_list_row() {
    if active() {
        ROWS.set(ROWS.get() + 1);
    }
}

/// Cumulative component-host renders and string list rows built on this thread.
pub fn observed() -> (u64, u64) {
    (HOSTS.get(), ROWS.get())
}
