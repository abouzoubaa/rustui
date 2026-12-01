//! Headless CPU-only fixtures for the release benchmark executable.
use super::{
    cpu::Snapshot,
    scripted::{PERIOD, ScriptedFixture, drain, scroll_position},
    *,
};
use std::sync::Arc;

#[path = "headless_warm.rs"]
mod warm;

const BATCH: usize = 100;

#[derive(Clone, Copy)]
enum Path {
    Frame(Scene),
    Highlight,
}

impl Path {
    fn scene(self) -> Scene {
        match self {
            Self::Frame(scene) => scene,
            Self::Highlight => Scene::Typing,
        }
    }

    fn prepare(
        self,
        cx: &mut gpui::TestAppContext,
        key: Option<u32>,
        setup_finished: impl FnOnce(),
    ) -> ScriptedFixture {
        let scene = self.scene();
        let mut fixture = ScriptedFixture::prepare_observing(scene, cx, setup_finished);
        cx.executor().advance_clock(if scene == Scene::Scroll {
            PERIOD
        } else {
            Duration::from_millis(100)
        });
        if matches!(self, Self::Highlight) {
            drain(&fixture.window);
            fixture.dispatch(scene, 0, key);
            fixture.window.p3_budget_tick(fixture.handle);
        }
        fixture
    }

    fn measure(
        self,
        fixture: &mut ScriptedFixture,
        cx: &gpui::TestAppContext,
        key: Option<u32>,
    ) -> Sample {
        let mut sample = Sample::new();
        match self {
            Self::Frame(scene) => {
                sample.record(|| {
                    fixture.dispatch(scene, 0, key);
                    fixture.finish_frame(scene);
                });
            }
            Self::Highlight => {
                let scheduler = cx.dispatcher.scheduler();
                let mut background_ticks = 0;
                // With no runnable background work, tick only advances timers
                // or polls foreground coordination and applies results.
                for _ in 0..10_000 {
                    if scheduler.pending_task_counts().1 == 0 {
                        if !scheduler.tick() {
                            assert!(background_ticks > 0, "no incremental highlighter work ran");
                            return sample;
                        }
                    } else {
                        let window = fixture.handle.window_id();
                        gpui::fast_latency_config(window, "p4_headless_worker_begin", [0.; 4]);
                        sample.record(|| assert!(scheduler.tick_background_only()));
                        gpui::fast_latency_config(window, "p4_headless_worker_end", [0.; 4]);
                        background_ticks += 1;
                    }
                }
                panic!("highlighter tasks never settled");
            }
        }
        sample
    }
}

fn allocations() -> Option<(u64, u64)> {
    #[cfg(feature = "p2-counters")]
    if let Some(totals) = bench_metrics::allocation_stats() {
        return Some((totals.allocations, totals.allocated_bytes));
    }
    None
}

struct Sample {
    nanoseconds: u128,
    user_s: f64,
    system_s: f64,
    allocations: Option<(u64, u64)>,
}

impl Sample {
    fn new() -> Self {
        Self {
            nanoseconds: 0,
            user_s: 0.,
            system_s: 0.,
            allocations: allocations().map(|_| (0, 0)),
        }
    }

    fn record(&mut self, operation: impl FnOnce()) {
        let before_allocations = allocations();
        let start_cpu = Snapshot::take().unwrap();
        let start = Instant::now();
        operation();
        let elapsed = start.elapsed().as_nanos();
        let end_cpu = Snapshot::take().unwrap();
        let after_allocations = allocations();
        let (user, system) = start_cpu.elapsed(end_cpu);
        self.nanoseconds += elapsed;
        self.user_s += user;
        self.system_s += system;
        if let Some((
            (total_count, total_bytes),
            ((before_count, before_bytes), (after_count, after_bytes)),
        )) = self
            .allocations
            .as_mut()
            .zip(before_allocations.zip(after_allocations))
        {
            *total_count += after_count - before_count;
            *total_bytes += after_bytes - before_bytes;
        }
    }
}

// Keep one document open, unlike the latency benchmark which restores the
// whole fixture after each key. An external memory observer can use the three
// snapshot calls as boundaries without putting a counting allocator in Lab.
fn typing_retention(iterations: usize) {
    let input = real_typing::keys();
    let keys = &input[..iterations];
    let expected = real_typing::expected_prefix(keys) + &editor_source();
    let mut cx = gpui::TestAppContext::build_with_text_system(
        gpui::TestDispatcher::new(0),
        None,
        rustui::headless_text_system(),
    );
    let mut fixture = ScriptedFixture::prepare(Scene::Typing, &mut cx);

    let _ = Snapshot::take().unwrap(); // warmed document
    for (index, &key) in keys.iter().enumerate() {
        cx.executor().advance_clock(Duration::from_millis(100));
        fixture.dispatch(Scene::Typing, index, Some(key));
        fixture.finish_frame(Scene::Typing);
    }
    fixture.window.update(|_, app| {
        assert!(fixture.owner.read(app).component().source == expected);
    });
    let _ = Snapshot::take().unwrap(); // final live document

    let dispatcher = cx.dispatcher.clone();
    cx.quit();
    drop(fixture);
    drop(cx);
    dispatcher.drain_tasks();
    let _ = Snapshot::take().unwrap(); // after fixture release and draining
    println!("HEADLESS_RETENTION {iterations}");
}

pub fn run(path: &str, iterations: usize) {
    if path == "typing-warm" || path == "typing-warm-verify" {
        warm::run(iterations, path == "typing-warm-verify");
        return;
    }
    if path == "typing-edit-matrix" || path == "typing-newline" {
        warm::run_edit_matrix(iterations, path == "typing-newline");
        return;
    }
    if path == "typing-enter-warm" {
        warm::enter::benchmark(iterations);
        return;
    }
    #[cfg(feature = "p2-counters")]
    if path == "typing-enter-oracle" {
        assert_eq!(iterations, 1);
        warm::enter::oracle();
        return;
    }
    if path == "typing-retention" {
        assert!(iterations > 0);
        typing_retention(iterations);
        return;
    }
    let path = match path {
        "typing" => Path::Frame(Scene::Typing),
        "highlight" => Path::Highlight,
        "scroll" => Path::Frame(Scene::Scroll),
        "log" => Path::Frame(Scene::Log),
        _ => panic!("unknown headless bench path {path}"),
    };
    assert!(iterations > 0);
    let input = real_typing::keys();
    let key = input.first().copied();
    let expected = real_typing::expected_prefix(&input[..1]) + &editor_source();
    let text = rustui::headless_text_system();
    let mut samples = Vec::with_capacity(iterations);
    let mut batches = Vec::with_capacity(iterations.div_ceil(BATCH));
    let mut batch = (0., 0.);
    let typing = matches!(path, Path::Frame(Scene::Typing));
    let mut phases = Vec::with_capacity(if typing { iterations } else { 0 });
    for index in 0..iterations {
        let iteration_start = Instant::now();
        let mut warmup_start = iteration_start;
        // The test platform owns no AppKit window and never renders pixels.
        let mut cx = gpui::TestAppContext::build_with_text_system(
            gpui::TestDispatcher::new(0),
            None,
            Arc::clone(&text),
        );
        let mut fixture = path.prepare(&mut cx, key, || warmup_start = Instant::now());
        let before_frames = fixture.window.update(|w, _| w.layout_stats().frames);
        let measurement_start = Instant::now();
        let sample = path.measure(&mut fixture, &cx, key);
        let verification_start = Instant::now();
        batch.0 += sample.user_s;
        batch.1 += sample.system_s;
        samples.push(sample);
        if (index + 1).is_multiple_of(BATCH) || index + 1 == iterations {
            batches.push(batch);
            batch = (0., 0.);
        }
        fixture.window.update(|w, app| {
            if path.scene() == Scene::Typing {
                assert!(fixture.owner.read(app).component().source == expected);
            }
            if path.scene() == Scene::Scroll {
                assert_eq!(scroll_position(w), 2.);
            }
            if path.scene() == Scene::Log {
                assert_eq!(fixture.native.read(app).lines.len(), INITIAL_LOG_LINES + 1);
            }
            if matches!(path, Path::Frame(_)) {
                assert!(w.layout_stats().frames > before_frames, "no scene built");
                assert!(!w.painted_scene().is_empty(), "empty scene built");
            }
        });
        let teardown_start = Instant::now();
        let dispatcher = cx.dispatcher.clone();
        cx.quit();
        drop(fixture);
        drop(cx);
        dispatcher.drain_tasks();
        if typing {
            let end = Instant::now();
            phases.push([
                (warmup_start - iteration_start).as_nanos(),
                (measurement_start - warmup_start).as_nanos(),
                (verification_start - measurement_start).as_nanos(),
                (teardown_start - verification_start).as_nanos(),
                (end - teardown_start).as_nanos(),
                (end - iteration_start).as_nanos(),
            ]);
        }
    }
    for (index, phase) in phases.into_iter().enumerate() {
        let [setup, warmup, operation, verify, teardown, total] = phase;
        println!(
            "HEADLESS_PHASE {} {setup} {warmup} {operation} {verify} {teardown} {total}",
            index + 1
        );
    }
    for (index, (user, system)) in batches.into_iter().enumerate() {
        println!("HEADLESS_BATCH {} {user:.9} {system:.9}", index + 1);
    }
    for sample in samples {
        let (allocations, bytes) = sample
            .allocations
            .map_or(("-".into(), "-".into()), |(count, bytes)| {
                (count.to_string(), bytes.to_string())
            });
        println!(
            "HEADLESS_SAMPLE {} {allocations} {bytes}",
            sample.nanoseconds
        );
    }
}
