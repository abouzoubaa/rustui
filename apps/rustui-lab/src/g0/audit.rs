//! Passive observations at existing playback wakes. This module is absent from shipping builds.
use std::{cell::Cell, mem::size_of_val, sync::OnceLock, time::Duration};

use rustui::gpui::{self, App, Entity, Focusable as _, Scene, Window};
use rustui::gpui_component::input::InputState;

thread_local! {
    static IDLE_FIELD: std::cell::RefCell<Option<Entity<InputState>>> = const { std::cell::RefCell::new(None) };
}

pub(super) fn watch_idle_field(app: &App) {
    app.observe_new::<InputState>(|_, _, cx| {
        IDLE_FIELD.with(|slot| slot.replace(Some(cx.entity())));
    })
    .detach();
}

pub(super) fn focus_idle_field(window: &mut Window, app: &mut App) -> bool {
    IDLE_FIELD.with_borrow(|field| {
        field.as_ref().is_some_and(|field| {
            let focus = field.read(app).focus_handle(app);
            window.focus(&focus, app);
            focus.is_focused(window)
        })
    })
}

pub(super) fn idle_caret(window: &Window, app: &App) -> Option<bool> {
    IDLE_FIELD.with_borrow(|field| {
        let field = field.as_ref()?.read(app);
        if !field.focus_handle(app).is_focused(window) {
            return None;
        }
        let (bounds, _) = field.cursor_layout()?;
        let bounds = bounds.scale(window.scale_factor());
        Some(window.painted_scene().quads.iter().any(|q| {
            let near = |a: gpui::ScaledPixels, b: gpui::ScaledPixels| (a.0 - b.0).abs() <= 1.0;
            near(q.bounds.origin.x, bounds.origin.x)
                && near(q.bounds.origin.y, bounds.origin.y)
                && near(q.bounds.size.width, bounds.size.width)
                && near(q.bounds.size.height, bounds.size.height)
        }))
    })
}

pub(super) fn enabled() -> bool {
    static ENABLED: OnceLock<bool> = OnceLock::new();
    *ENABLED.get_or_init(|| std::env::var("RUSTUI_P2_COUNTERS").as_deref() == Ok("1"))
}

#[derive(Clone, Copy, Default)]
struct Work {
    roots: u64,
    list_renders: u64,
    cloned_lines: u64,
    built_rows: u64,
}

thread_local! { static WORK: Cell<Work> = const { Cell::new(Work {roots:0, list_renders:0, cloned_lines:0, built_rows:0}) }; }

fn count(update: impl FnOnce(&mut Work)) {
    if enabled() {
        WORK.with(|cell| {
            let mut work = cell.get();
            update(&mut work);
            cell.set(work);
        });
    }
}

pub(super) fn root_body() {
    count(|w| w.roots += 1);
}
pub(super) fn list_render(lines: usize) {
    count(|w| {
        w.list_renders += 1;
        w.cloned_lines += lines as u64;
    });
}
pub(super) fn list_rows(rows: usize) {
    count(|w| w.built_rows += rows as u64);
}

fn primitives(scene: &Scene) -> (usize, usize) {
    let mut count = 0;
    let mut bytes = 0;
    macro_rules! add {
        ($($field:ident),+) => {$({
            count += scene.$field.len();
            bytes += size_of_val(scene.$field.as_slice());
        })+};
    }
    add!(
        quads,
        shadows,
        underlines,
        monochrome_sprites,
        subpixel_sprites,
        polychrome_sprites,
        paths,
        surfaces
    );
    bytes += scene
        .paths
        .iter()
        .map(|path| size_of_val(path.vertices.as_slice()))
        .sum::<usize>();
    (count, bytes)
}

#[derive(Clone, Copy, Default)]
struct Snapshot {
    internal: gpui::p2_work::Snapshot,
    frames: u64,
    built: u64,
    reused: u64,
    measures: u64,
    style_writes: u64,
    host_renders: u64,
    hover_rows: u64,
    allocs: u64,
    bytes: u64,
}

impl Snapshot {
    fn take(window: &Window) -> Self {
        let s = window.layout_stats();
        let a = bench_metrics::allocation_stats().expect("use the diagnostic Lab executable");
        let (host_renders, hover_rows) = rustui::p2_counters::observed();
        Self {
            internal: gpui::p2_work::snapshot(),
            host_renders,
            hover_rows,
            frames: s.frames,
            built: s.views_built,
            reused: s.views_reused,
            measures: s.measure_calls,
            style_writes: s.style_writes,
            allocs: a.allocations,
            bytes: a.allocated_bytes,
        }
    }
}

struct Observation {
    tick: usize,
    counters: Snapshot,
    work: Work,
    primitives: usize,
    scene_bytes: usize,
}

pub(super) struct Capture {
    previous: Snapshot,
    samples: Vec<Observation>,
    types_at_start: Vec<(&'static str, u64)>,
    dropped: usize,
}

impl Capture {
    pub(super) fn start(window: &Window, duration: Duration) -> Self {
        let capacity = usize::try_from(duration.as_secs())
            .unwrap()
            .saturating_mul(250)
            + 2;
        let samples = Vec::with_capacity(capacity);
        WORK.with(|w| w.set(Work::default()));
        Self {
            previous: Snapshot::take(window),
            types_at_start: gpui::p2_work::rendered_types(),
            samples,
            dropped: 0,
        }
    }

    pub(super) fn observe(&mut self, window: &Window, tick: usize) {
        let now = Snapshot::take(window);
        if now.frames == self.previous.frames {
            return;
        }
        let last = std::mem::replace(&mut self.previous, now);
        let work = WORK.with(Cell::take);
        if self.samples.len() == self.samples.capacity() {
            self.dropped += 1;
            return;
        }
        let (primitives, scene_bytes) = primitives(window.painted_scene());
        self.samples.push(Observation {
            tick,
            counters: Snapshot {
                internal: gpui::p2_work::Snapshot {
                    rendered: now.internal.rendered - last.internal.rendered,
                    notified_views: now.internal.notified_views - last.internal.notified_views,
                    invalidating_entities: now.internal.invalidating_entities
                        - last.internal.invalidating_entities,
                    prepainted: now.internal.prepainted - last.internal.prepainted,
                    bounds_computed: now.internal.bounds_computed - last.internal.bounds_computed,
                    solver_dirty: now.internal.solver_dirty - last.internal.solver_dirty,
                    leaves_computed: now.internal.leaves_computed - last.internal.leaves_computed,
                    inserted: now.internal.inserted - last.internal.inserted,
                    replayed: now.internal.replayed - last.internal.replayed,
                },
                host_renders: now.host_renders - last.host_renders,
                hover_rows: now.hover_rows - last.hover_rows,
                frames: now.frames - last.frames,
                built: now.built - last.built,
                reused: now.reused - last.reused,
                measures: now.measures - last.measures,
                style_writes: now.style_writes - last.style_writes,
                allocs: now.allocs - last.allocs,
                bytes: now.bytes - last.bytes,
            },
            work,
            primitives,
            scene_bytes,
        });
    }

    pub(super) fn flush(self) {
        for (name, total) in gpui::p2_work::rendered_types() {
            let start = self
                .types_at_start
                .iter()
                .find(|(old, _)| *old == name)
                .map_or(0, |(_, n)| *n);
            if total > start {
                eprintln!("P2_RENDER_TYPE {} {}", total - start, name);
            }
        }
        assert_eq!(self.dropped, 0, "diagnostic observation buffer overflow");
        for sample in self.samples {
            let Observation {
                tick,
                counters: s,
                work: w,
                primitives,
                scene_bytes,
            } = sample;
            let c = s.internal;
            eprintln!(
                "P2_FRAME {{\"draws\":{},\"tick\":{tick},\"rendered\":{},\"notified_views\":{},\"invalidating_entities\":{},\"prepainted\":{},\"bounds_computed\":{},\"solver_dirty\":{},\"leaves_computed\":{},\"inserted\":{},\"replayed\":{}}}",
                s.frames,
                c.rendered,
                c.notified_views,
                c.invalidating_entities,
                c.prepainted,
                c.bounds_computed,
                c.solver_dirty,
                c.leaves_computed,
                c.inserted,
                c.replayed
            );
            eprintln!(
                "P2_WORK {{\"tick\":{tick},\"draws\":{},\"views_built\":{},\"views_reused\":{},\"measure_calls\":{},\"style_writes\":{},\"process_allocations\":{},\"allocated_bytes\":{},\"host_renders\":{},\"hover_rows\":{},\"root_bodies\":{},\"list_renders\":{},\"cloned_line_handles\":{},\"rows_built\":{},\"last_scene_primitives\":{primitives},\"last_scene_primitive_bytes\":{scene_bytes}}}",
                s.frames,
                s.built,
                s.reused,
                s.measures,
                s.style_writes,
                s.allocs,
                s.bytes,
                s.host_renders,
                s.hover_rows,
                w.roots,
                w.list_renders,
                w.cloned_lines,
                w.built_rows
            );
        }
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn probe_distinguishes_new_replayed_and_clipped_primitives() {
        let bounds = gpui::Bounds::new(
            gpui::point(0.0.into(), 0.0.into()),
            gpui::size(10.0.into(), 10.0.into()),
        );
        let mut source = Scene::default();
        let start = gpui::p2_work::snapshot();
        source.insert_primitive(gpui::Quad {
            bounds,
            content_mask: gpui::ContentMask { bounds },
            ..Default::default()
        });
        source.insert_primitive(gpui::Quad::default());
        let mut destination = Scene::default();
        destination.replay(0..source.len(), &source);
        assert_eq!((source.quads.len(), destination.quads.len()), (1, 1));
        let end = gpui::p2_work::snapshot();
        let active = u64::from(enabled());
        assert_eq!(end.inserted - start.inserted, 2 * active);
        assert_eq!(end.replayed - start.replayed, active);
    }

    #[test]
    fn primitive_payload_counts_initialized_elements_without_capacity_or_scene_metadata() {
        let mut s = Scene::default();
        s.quads.reserve(16);
        assert_eq!(primitives(&s), (0, 0));
        s.quads.push(gpui::Quad::default());
        assert_eq!(primitives(&s), (1, std::mem::size_of::<gpui::Quad>()));
    }
}
