//! Counters for the unshipped, single-window RustUI Lab audit.
use crate::EntityId;

use std::{
    cell::RefCell,
    collections::{HashMap, HashSet},
};
use taffy::{NodeId, TaffyTree, TraversePartialTree};

#[derive(Clone, Copy, Default)]
#[doc(hidden)]
pub struct Snapshot {
    pub rendered: u64,
    pub notified_views: u64,
    pub invalidating_entities: u64,
    pub prepainted: u64,
    pub bounds_computed: u64,
    pub solver_dirty: u64,
    pub leaves_computed: u64,
    pub inserted: u64,
    pub replayed: u64,
}

#[derive(Default)]
struct Audit {
    totals: Snapshot,
    views: HashMap<EntityId, &'static str>,
    by_type: HashMap<&'static str, u64>,
    pending: HashSet<EntityId>,
    rendered: HashSet<EntityId>,
    dirty: HashSet<NodeId>,
    bounds: HashSet<NodeId>,
    leaves: HashSet<NodeId>,
    scratch: Vec<NodeId>,
}
thread_local! { static AUDIT: RefCell<Audit> = RefCell::default(); }

fn enabled() -> bool {
    static ENABLED: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    *ENABLED.get_or_init(|| std::env::var("RUSTUI_P2_COUNTERS").as_deref() == Ok("1"))
}

pub(crate) fn frame() {
    if !enabled() {
        return;
    }
    AUDIT.with_borrow_mut(|a| {
        a.totals.notified_views += a
            .pending
            .iter()
            .filter(|id| a.views.contains_key(id))
            .count() as u64;
        a.totals.invalidating_entities += a.pending.len() as u64;
        a.pending.clear();
        a.rendered.clear();
        a.dirty.clear();
        a.bounds.clear();
        a.leaves.clear();
    });
}
pub(crate) fn notified(id: EntityId) {
    if !enabled() {
        return;
    }
    AUDIT.with_borrow_mut(|a| {
        a.pending.insert(id);
    });
}
pub(crate) fn rendered<V>(id: EntityId) {
    if !enabled() {
        return;
    }
    AUDIT.with_borrow_mut(|a| {
        let name = std::any::type_name::<V>();
        a.views.entry(id).or_insert(name);
        if a.rendered.insert(id) {
            a.totals.rendered += 1;
            *a.by_type.entry(name).or_default() += 1;
        }
    });
}
pub(crate) fn prepaint() {
    if !enabled() {
        return;
    }
    AUDIT.with_borrow_mut(|a| a.totals.prepainted += 1);
}
pub(crate) fn computed(id: NodeId) {
    if !enabled() {
        return;
    }
    AUDIT.with_borrow_mut(|a| a.totals.bounds_computed += u64::from(a.bounds.insert(id)));
}
pub(crate) fn leaf(id: NodeId) {
    if !enabled() {
        return;
    }
    AUDIT.with_borrow_mut(|a| a.totals.leaves_computed += u64::from(a.leaves.insert(id)));
}
pub(crate) fn before_solve<T>(tree: &TaffyTree<T>, root: NodeId) {
    if !enabled() {
        return;
    }
    AUDIT.with_borrow_mut(|a| {
        a.scratch.push(root);
        while let Some(id) = a.scratch.pop() {
            if tree.dirty(id).expect("live layout node") && a.dirty.insert(id) {
                a.totals.solver_dirty += 1;
            }
            a.scratch.extend(tree.child_ids(id));
        }
    });
}
pub(crate) fn inserted() {
    if !enabled() {
        return;
    }
    AUDIT.with_borrow_mut(|a| a.totals.inserted += 1);
}
pub(crate) fn after_replay(before: u64) {
    if !enabled() {
        return;
    }
    AUDIT.with_borrow_mut(|a| a.totals.replayed += a.totals.inserted - before);
}
#[doc(hidden)]
pub fn snapshot() -> Snapshot {
    AUDIT.with_borrow(|a| a.totals)
}
#[doc(hidden)]
pub fn rendered_types() -> Vec<(&'static str, u64)> {
    AUDIT.with_borrow(|a| a.by_type.iter().map(|(&name, &n)| (name, n)).collect())
}

static FULL_INJECTIONS: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);
static FULL_HIGHLIGHTS: std::sync::atomic::AtomicU64 = std::sync::atomic::AtomicU64::new(0);

#[doc(hidden)]
pub fn syntax_counts() -> (u64, u64) {
    use std::sync::atomic::Ordering::Relaxed;
    (FULL_INJECTIONS.load(Relaxed), FULL_HIGHLIGHTS.load(Relaxed))
}

#[doc(hidden)]
pub fn note_full_syntax(injection: bool) {
    if enabled() {
        let counter = if injection { &FULL_INJECTIONS } else { &FULL_HIGHLIGHTS };
        counter.fetch_add(1, std::sync::atomic::Ordering::Relaxed);
    }
}
