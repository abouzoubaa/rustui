//! Passive observations at existing playback wakes. This module is absent from shipping builds.
use std::{cell::Cell, mem::size_of_val, sync::OnceLock, time::Duration};

use gpui::{Scene, Window};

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
        assert_eq!(self.dropped, 0, "diagnostic observation buffer overflow");
        for sample in self.samples {
            let Observation {
                tick,
                counters: s,
                work: w,
                primitives,
                scene_bytes,
            } = sample;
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
    fn primitive_payload_counts_initialized_elements_without_capacity_or_scene_metadata() {
        let mut s = Scene::default();
        s.quads.reserve(16);
        assert_eq!(primitives(&s), (0, 0));
        s.quads.push(gpui::Quad::default());
        assert_eq!(primitives(&s), (1, std::mem::size_of::<gpui::Quad>()));
    }
}
