//! Successive edits with the same clock and refresh sequence as the P3a fixture.
use super::*;

#[path = "headless_edits.rs"]
mod edits;

#[path = "headless_enter.rs"]
pub(super) mod enter;

pub(super) fn run_edit_matrix(repetitions: usize, newline_only: bool) {
    edits::run(repetitions, newline_only);
}

const KEYS_PER_BATCH: usize = 200;
#[cfg(feature = "p2-counters")]
const LIVE_HEAP_LIMIT_BYTES: i64 = 2_000_000;
const KEY_INTERVAL: Duration = Duration::from_millis(100);

struct Mark {
    cpu: Snapshot,
    wall: Instant,
}

impl Mark {
    fn take() -> Self {
        let cpu = Snapshot::take().expect("process CPU snapshot");
        Self {
            cpu,
            wall: Instant::now(),
        }
    }

    fn since(&self, start: &Self) -> Timing {
        let (user, system) = start.cpu.elapsed(self.cpu);
        Timing {
            wall_ns: (self.wall - start.wall).as_nanos(),
            cpu_s: user + system,
        }
    }
}

struct Timing {
    wall_ns: u128,
    cpu_s: f64,
}

struct KeySample {
    immediate_bounds: (Instant, Instant),
    immediate: Timing,
    total: Timing,
    allocations: Option<(u64, u64)>,
}

fn measure_key(fixture: &mut ScriptedFixture, index: usize, key: u32) -> KeySample {
    let frames = fixture.window.update(|w, _| w.layout_stats().frames);
    let editor = fixture.editor.as_ref().expect("typing editor").clone();
    let mut frame = None;
    let mut observe = |window: &mut gpui::VisualTestContext| {
        if frame.is_none()
            && window.update(|w, app| {
                w.layout_stats().frames > frames && editor.read(app).fast_current_text_was_painted()
            })
        {
            frame = Some(Mark::take());
        }
    };

    let before_allocations = allocations();
    let start = Mark::take();
    fixture.dispatch(Scene::Typing, index, Some(key));
    observe(&mut fixture.window);
    fixture.finish_typing_observing(observe);
    let end = Mark::take();
    let after_allocations = allocations();

    let frame = frame.expect("the key must reach a built frame");
    KeySample {
        immediate_bounds: (start.wall, frame.wall),
        immediate: frame.since(&start),
        total: end.since(&start),
        allocations: before_allocations
            .zip(after_allocations)
            .map(|(before, after)| (after.0 - before.0, after.1 - before.1)),
    }
}

#[cfg(feature = "p2-counters")]
#[derive(Clone, Copy, Debug, PartialEq, Eq)]
struct Work([u64; 8]);

#[cfg(feature = "p2-counters")]
impl Work {
    fn snapshot(fixture: &mut ScriptedFixture) -> Self {
        let frames = fixture.window.update(|w, _| w.layout_stats().frames);
        let work = gpui::p2_work::snapshot();
        let (injections, highlights) = gpui::p2_work::syntax_counts();
        Self([
            frames,
            work.rendered,
            work.bounds_computed,
            work.leaves_computed,
            work.solver_dirty,
            work.prepainted,
            injections,
            highlights,
        ])
    }

    fn since(self, before: Self) -> Self {
        Self(std::array::from_fn(|i| self.0[i] - before.0[i]))
    }
}

fn final_scene(fixture: &mut ScriptedFixture, expected: &str) -> String {
    let editor = fixture.editor.as_ref().expect("typing editor");
    fixture.window.update(|w, app| {
        let editor = editor.read(app);
        assert_eq!(fixture.owner.read(app).component().source, expected);
        assert!(
            editor.text() == expected,
            "native editor text differs from the expected edit sequence"
        );
        assert!(
            editor.fast_current_text_was_painted(),
            "final scene has stale text"
        );
        let scene = w.painted_scene();
        assert!(!scene.monochrome_sprites.is_empty() || !scene.subpixel_sprites.is_empty());
        format!(
            "{:?}{:?}{:?}{:?}{:?}{:?}{:?}{:?}",
            scene.quads,
            scene.shadows,
            scene.paths,
            scene.underlines,
            scene.monochrome_sprites,
            scene.subpixel_sprites,
            scene.polychrome_sprites,
            scene.surfaces
        )
    })
}

fn context(text: &Arc<dyn gpui::PlatformTextSystem>) -> gpui::TestAppContext {
    gpui::TestAppContext::build_with_text_system(
        gpui::TestDispatcher::new(0),
        None,
        Arc::clone(text),
    )
}

fn close(cx: gpui::TestAppContext, fixture: ScriptedFixture) {
    let dispatcher = cx.dispatcher.clone();
    cx.quit();
    drop(fixture);
    drop(cx);
    dispatcher.drain_tasks();
}

#[cfg(feature = "p2-counters")]
fn reference(
    text: &Arc<dyn gpui::PlatformTextSystem>,
    keys: &[u32],
    expected: &str,
) -> (Vec<Work>, String) {
    let mut cx = context(text);
    let mut fixture = ScriptedFixture::prepare(Scene::Typing, &mut cx);
    let mut previous = Work::snapshot(&mut fixture);
    let mut work = Vec::with_capacity(keys.len());
    for (index, &key) in keys.iter().enumerate() {
        cx.executor().advance_clock(KEY_INTERVAL);
        fixture.dispatch(Scene::Typing, index, Some(key));
        fixture.finish_frame(Scene::Typing);
        let after = Work::snapshot(&mut fixture);
        work.push(after.since(previous));
        previous = after;
    }
    let scene = final_scene(&mut fixture, expected);
    close(cx, fixture);
    assert!(
        work.iter().any(|step| step.0[1] > 0),
        "P3a work counters are disabled"
    );
    let mut totals = [0; 8];
    for step in &work {
        for (total, count) in totals.iter_mut().zip(step.0) {
            *total += count;
        }
    }
    println!("HEADLESS_WARM_REFERENCE {totals:?}");
    (work, scene)
}

pub(super) fn run(iterations: usize, verify: bool) {
    assert!(iterations > 0 && iterations.is_multiple_of(KEYS_PER_BATCH));
    assert!(gpui::fast_g5_profile_enabled() && gpui::fast_draw_first_enabled());
    assert!(
        !native_input::enabled(),
        "headless typing requires the scripted keyboard path"
    );
    if verify {
        assert!(
            iterations >= 10 * KEYS_PER_BATCH,
            "verification requires ten batches"
        );
        assert!(
            allocations().is_some(),
            "verification requires the counting allocator"
        );
    }
    let keys = real_typing::keys();
    let keys = &keys[..KEYS_PER_BATCH];
    let expected = real_typing::expected_prefix(keys) + &editor_source();
    let text = rustui::headless_text_system();

    #[cfg(feature = "p2-counters")]
    let reference = verify.then(|| reference(&text, keys, &expected));
    #[cfg(feature = "p2-counters")]
    let mut live_reference = None;
    let mut allocation_reference: Option<(u64, u64)> = None;
    let mut samples = Vec::with_capacity(iterations);
    let mut reference_scene = None;
    #[cfg(feature = "p2-counters")]
    let mut enter_counts = [0_u32; 5];
    let start = Instant::now();
    for batch in 0..iterations / KEYS_PER_BATCH {
        let mut cx = context(&text);
        let mut fixture = ScriptedFixture::prepare(Scene::Typing, &mut cx);
        #[cfg(feature = "p2-counters")]
        let warm_heap = bench_metrics::allocation_stats().map(|stats| stats.live_bytes());
        #[cfg(feature = "p2-counters")]
        let mut previous = reference.as_ref().map(|_| Work::snapshot(&mut fixture));
        let scheduler = cx.dispatcher.scheduler();
        for (index, &key) in keys.iter().enumerate() {
            cx.executor().advance_clock(KEY_INTERVAL);
            #[cfg(feature = "p2-counters")]
            if key == 10 {
                rustui::gpui_component::input::start_syntax_context_probe();
            }
            let sample = measure_key(&mut fixture, index, key);
            #[cfg(feature = "p2-counters")]
            if key == 10 {
                let [calls, parses, timeouts] =
                    rustui::gpui_component::input::take_syntax_context_probe();
                enter_counts[0] += 1;
                enter_counts[1] += u32::from(calls != 0);
                enter_counts[2] += calls;
                enter_counts[3] += parses;
                enter_counts[4] += timeouts;
            }
            assert_eq!(
                scheduler.pending_task_counts(),
                (0, 0),
                "runnable work spilled past key {index}"
            );
            samples.push(sample);
            #[cfg(feature = "p2-counters")]
            if let Some(((work, _), previous)) = reference.as_ref().zip(previous.as_mut()) {
                let after = Work::snapshot(&mut fixture);
                assert_eq!(
                    after.since(*previous),
                    work[index],
                    "batch {batch}, key {index} work differs from P3a"
                );
                *previous = after;
            }
        }
        let scene = final_scene(&mut fixture, &expected);
        #[cfg(feature = "p2-counters")]
        if let Some((_, reference_scene)) = &reference {
            assert!(
                scene == *reference_scene,
                "batch {batch} scene differs from P3a"
            );
        }
        match &reference_scene {
            Some(reference) => assert!(scene == *reference, "batch {batch} final scene differs"),
            None => reference_scene = Some(scene),
        }
        #[cfg(feature = "p2-counters")]
        let live_heap = bench_metrics::allocation_stats().map(|stats| stats.live_bytes());
        close(cx, fixture);
        if verify {
            let batch_start = batch * KEYS_PER_BATCH;
            let (requests, bytes) =
                samples[batch_start..]
                    .iter()
                    .fold((0_u64, 0_u64), |sum, row| {
                        let (requests, bytes) =
                            row.allocations.expect("per-key allocation counters");
                        (sum.0 + requests, sum.1 + bytes)
                    });
            let baseline = allocation_reference.get_or_insert((requests, bytes));
            assert!(
                requests.abs_diff(baseline.0) <= baseline.0 / 100
                    && bytes.abs_diff(baseline.1) <= baseline.1 / 100,
                "batch {batch} allocations vary by more than 1% from the first batch"
            );
            println!("HEADLESS_WARM_ALLOC {} {requests} {bytes}", batch + 1);
        }
        #[cfg(feature = "p2-counters")]
        if verify {
            let after_close = bench_metrics::allocation_stats().unwrap().live_bytes();
            let observed = [warm_heap.unwrap(), live_heap.unwrap(), after_close];
            let baseline = live_reference.get_or_insert(observed);
            for (observed, baseline) in observed.into_iter().zip(*baseline) {
                assert!(
                    observed - baseline <= LIVE_HEAP_LIMIT_BYTES,
                    "batch {batch} live heap grew by more than 2 MB"
                );
            }
            println!("HEADLESS_WARM_HEAP {} {observed:?}", batch + 1);
        }
    }
    #[cfg(feature = "p2-counters")]
    println!("HEADLESS_REALISTIC_ENTER_COUNTS {enter_counts:?}");
    println!("HEADLESS_WARM_RUNTIME {}", start.elapsed().as_nanos());
    for (index, sample) in samples.iter().enumerate() {
        let (allocations, bytes) = sample.allocations.map_or_else(
            || ("-".into(), "-".into()),
            |(count, bytes)| (count.to_string(), bytes.to_string()),
        );
        println!(
            "HEADLESS_WARM_SAMPLE {} {} {} {:.9} {} {:.9} {allocations} {bytes}",
            index / KEYS_PER_BATCH + 1,
            index % KEYS_PER_BATCH + 1,
            sample.immediate.wall_ns,
            sample.immediate.cpu_s,
            sample.total.wall_ns,
            sample.total.cpu_s,
        );
    }
}
