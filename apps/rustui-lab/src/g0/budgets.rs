use super::{
    scripted::{self, PERIOD, ScriptedFixture},
    *,
};

fn report(workload: &str, metric: &str, measured: u64) {
    println!("P3A {workload} {metric} {measured}");
}

#[gpui::test]
#[ignore = "invoked in isolated workloads by check_work_budgets.py"]
fn scripted_work_counts(cx: &mut gpui::TestAppContext) {
    let workload = std::env::var("RUSTUI_P3_WORKLOAD").unwrap();
    let scene = Scene::parse(&workload).unwrap();
    let slot = gpui::fast_refresh_slot_requested();
    let label = if matches!(scene, Scene::Scroll | Scene::Drag) {
        format!("{workload}_{}", if slot { "on" } else { "off" })
    } else {
        workload
    };

    let mut fixture = ScriptedFixture::prepare(scene, cx);
    let input = real_typing::keys();
    let steps = match scene {
        Scene::Typing | Scene::Scroll => 200,
        Scene::Idle => 20,
        Scene::Hover | Scene::Log => 100,
        Scene::Drag => 300,
        _ => unreachable!(),
    };
    let mut last_position = f32::NEG_INFINITY;
    let mut backwards = 0;
    let mut maximum_primitives = 0;
    let mut primitives = 0;
    let mut min_frames = u64::MAX;
    let mut max_frames = 0;
    let mut last_frames = fixture.window.update(|w, _| w.layout_stats().frames);
    let first_frames = last_frames;
    let mut caret_visible = fixture.window.update(|w, a| audit::idle_caret(w, a));
    assert!(scene != Scene::Idle || caret_visible.is_some());
    let before = gpui::p2_work::snapshot();
    let before_types = (scene == Scene::Idle).then(gpui::p2_work::rendered_types);
    let before_rows = rustui::p2_counters::observed().1;
    let before_log = audit::row_count();
    let before_syntax = gpui::p2_work::syntax_counts();
    let extra = std::env::var_os("RUSTUI_P3_EXTRA_WORK").is_some();
    let expected_text = (scene == Scene::Typing).then(|| {
        real_typing::expected_prefix(&input[..steps + usize::from(extra)]) + &editor_source()
    });
    let before_alloc = bench_metrics::allocation_stats().unwrap();
    let operation_interval = match scene {
        Scene::Idle => Duration::from_millis(500),
        Scene::Typing | Scene::Log => Duration::from_millis(100),
        _ => PERIOD,
    };
    for index in 0..steps + usize::from(extra) {
        cx.executor().advance_clock(operation_interval);
        fixture.dispatch(scene, index, input.get(index).copied());
        fixture.finish_frame(scene);
        fixture.window.update(|w, a| {
            let frames = w.layout_stats().frames;
            let built = frames - last_frames;
            min_frames = min_frames.min(built);
            max_frames = max_frames.max(built);
            last_frames = frames;
            let scene_data = w.painted_scene();
            if matches!(scene, Scene::Drag | Scene::Scroll) {
                let count = audit::primitives(scene_data).0 as u64;
                maximum_primitives = maximum_primitives.max(count);
                primitives += count;
                let position = if scene == Scene::Drag {
                    let card = scene_data
                        .quads
                        .iter()
                        .find(|q| q.background.as_solid() == Some(gpui::rgb(0x4284d6).into()))
                        .expect("drag card in built scene");
                    card.bounds.origin.x.0 / w.scale_factor() - (PAD + 80.)
                } else {
                    scripted::scroll_position(w)
                };
                backwards += u64::from(position < last_position);
                assert_eq!(position, 2. * (index + 1) as f32, "{label} step {index}");
                last_position = position;
            }
            if scene == Scene::Idle {
                let visible = audit::idle_caret(w, a).expect("focused caret");
                assert_eq!(Some(!visible), caret_visible, "blink {index}");
                caret_visible = Some(visible);
            }
        });
    }
    let after_alloc = bench_metrics::allocation_stats().unwrap();
    let after_syntax = gpui::p2_work::syntax_counts();
    let after = gpui::p2_work::snapshot();
    report(&label, "steps", steps as u64);
    match scene {
        Scene::Typing => {
            fixture.window.update(|_, a| {
                assert!(
                    fixture.owner.read(a).component().source == expected_text.unwrap(),
                    "editor text diverged from the scripted edit sequence",
                );
            });
            report(&label, "frames", last_frames - first_frames);
            report(&label, "frame_min", min_frames);
            report(&label, "frame_max", max_frames);
            report(&label, "views", after.rendered - before.rendered);
            report(
                &label,
                "layout_nodes",
                after.bounds_computed - before.bounds_computed,
            );
            report(
                &label,
                "layout_leaves",
                after.leaves_computed - before.leaves_computed,
            );
            report(
                &label,
                "layout_dirty",
                after.solver_dirty - before.solver_dirty,
            );
            report(&label, "prepaints", after.prepainted - before.prepainted);
            report(&label, "injections_full", after_syntax.0 - before_syntax.0);
            report(&label, "highlight_full", after_syntax.1 - before_syntax.1);
            report(
                &label,
                "allocations",
                after_alloc.allocations - before_alloc.allocations,
            );
            report(
                &label,
                "allocated_bytes",
                after_alloc.allocated_bytes - before_alloc.allocated_bytes,
            );
        }
        Scene::Idle => {
            report(&label, "frames", last_frames - first_frames);
            report(&label, "frame_min", min_frames);
            report(&label, "frame_max", max_frames);
            report(&label, "views", after.rendered - before.rendered);
            let baseline = before_types.unwrap();
            for (name, count) in gpui::p2_work::rendered_types() {
                let old = baseline
                    .iter()
                    .find(|(key, _)| *key == name)
                    .map_or(0, |(_, c)| *c);
                if count > old {
                    assert!(
                        name.starts_with("gpui_base::input::state::InputBaseState<")
                            || name
                                == "rustui::runtime::component_host::ComponentHost<rustui_lab::g0::Benchmark>",
                        "idle re-rendered an unrelated view: {name}",
                    );
                }
            }
        }
        Scene::Hover => report(
            &label,
            "rows",
            rustui::p2_counters::observed().1 - before_rows,
        ),
        Scene::Log => report(&label, "rows", audit::row_count() - before_log),
        Scene::Drag | Scene::Scroll => {
            report(&label, "frames", last_frames - first_frames);
            report(&label, "frame_min", min_frames);
            report(&label, "frame_max", max_frames);
            report(&label, "primitives", primitives);
            report(&label, "primitive_max", maximum_primitives);
            report(&label, "backwards", backwards);
        }
        _ => unreachable!(),
    }
}
