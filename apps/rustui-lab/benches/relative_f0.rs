//! Sustained versions of the four F0 test-window workloads. One explicit
//! Window::draw per operation, plus any automatic draws during input dispatch. Test windows have no physical presentations.
#![cfg(target_os = "macos")]

use rustui::{
    components::{
        advanced::CodeEditor,
        data::collection::{Collection, CollectionItem},
    },
    prelude::{Text, VStack},
    runtime::ComponentHost,
    view::View,
};
use rustui::{gpui, gpui_component, prelude::Binding};
use std::{rc::Rc, time::Instant};

#[path = "../src/g0/cpu.rs"]
mod cpu;

fn theme(cx: &mut gpui::TestAppContext) {
    let theme = rustui::theme::parse_theme(include_str!("../../../themes/macos27.json")).unwrap();
    cx.update(|app| {
        gpui_component::init(app);
        rustui::theme::activate_theme(&theme, Some(rustui::theme::AppearanceMode::Dark), app)
            .unwrap();
    });
}

// A counter-based input stream lets both arms execute the exact same sequence.
// The calibration run uses the same warmup with a smaller operation count.
fn measure(
    batch: usize,
    window: &mut gpui::VisualTestContext,
    mut operation: impl FnMut(usize, &mut gpui::VisualTestContext),
) -> usize {
    let batches: usize = std::env::var("RUSTUI_F0_BATCHES").unwrap().parse().unwrap();
    assert!(batches > 0);
    let count = batch.checked_mul(batches).unwrap();
    let mut samples = Vec::with_capacity(count);
    for i in 0..batch {
        operation(i, window);
    }
    let frames_before = window.update(|win, _| win.layout_stats().frames);
    let background = cpu::Background::start().unwrap();
    let cpu_start = cpu::Snapshot::take().unwrap();
    let start = Instant::now();
    for i in 0..count {
        let tick = Instant::now();
        operation(i, window);
        samples.push(u64::try_from(tick.elapsed().as_nanos()).unwrap());
    }
    let elapsed = start.elapsed().as_secs_f64();
    let (user, system) = cpu_start.elapsed(cpu::Snapshot::take().unwrap());
    if let Some(bg) = background {
        bg.finish(user + system).unwrap();
    }
    let frames = window.update(|win, _| win.layout_stats().frames) - frames_before;
    assert!(
        frames >= count as u64,
        "every operation includes an explicit draw"
    );
    let mean_ms = samples.iter().map(|n| *n as f64).sum::<f64>() / count as f64 / 1e6;
    samples.sort_unstable();
    let percentile_ms = |p: usize| samples[(count * p).div_ceil(100) - 1] as f64 / 1e6;
    let median = percentile_ms(50);
    let p95 = percentile_ms(95);
    println!(
        r#"RUSTUI_F0 {{"operations":{count},"frames":{frames},"presents":0,"warmup_operations":{batch},"elapsed_s":{elapsed},"user_s":{user},"system_s":{system},"operation_mean_ms":{mean_ms},"operation_median_ms":{median},"operation_p95_ms":{p95}}}"#
    );
    count
}

struct Rows(Rc<[CollectionItem<usize>]>);
impl View for Rows {
    fn body(&self) -> impl View {
        Collection::new("f0-long-list", self.0.clone(), 560., 28., |index, value| {
            Text(format!("row {index}: item {value}"))
        })
        .label("F0 long-list benchmark")
    }
}

#[gpui::test]
fn scroll(cx: &mut gpui::TestAppContext) {
    theme(cx);
    let rows = (0..5000)
        .map(|i| CollectionItem::new(format!("row-{i}"), i))
        .collect::<Vec<_>>()
        .into();
    let (_, w) = cx.add_window_view(|_, app| ComponentHost::new(Rows(rows), app));
    w.update(|win, app| {
        win.draw(app).clear(app);
    });
    measure(300, w, |i, w| {
        w.simulate_event(gpui::ScrollEvent {
            position: gpui::point(gpui::px(200.), gpui::px(200.)),
            delta: gpui::ScrollDelta::Pixels(gpui::point(
                gpui::px(0.),
                gpui::px(if i % 2 == 0 { -84. } else { 84. }),
            )),
            ..Default::default()
        });
        w.update(|win, app| {
            win.draw(app).clear(app);
        });
    });
}

struct Editor(String);
impl View for Editor {
    fn body(&self) -> impl View {
        CodeEditor(
            "f0-large-editor",
            Binding::new(self.0.clone(), |o: &Self| o.0.clone(), |o, v| o.0 = v),
        )
        .language("rust")
        .height(560.)
    }
}

#[gpui::test]
fn typing(cx: &mut gpui::TestAppContext) {
    theme(cx);
    let source = (0..10000)
        .map(|i| format!("fn value_{i}() -> &'static str {{ \"text\" }}\n"))
        .collect::<String>();
    let expected = source.clone();
    let (owner, w) = cx.add_window_view(|_, app| ComponentHost::new(Editor(source), app));
    w.update(|win, app| {
        win.draw(app).clear(app);
    });
    w.simulate_click(
        gpui::point(gpui::px(100.), gpui::px(30.)),
        gpui::Modifiers::default(),
    );
    measure(200, w, |i, w| {
        // Undo each run of 100 insertions with 100 single-character deletions.
        // This bounds line length and the cost of parsing over a sustained run.
        if i % 200 < 100 {
            w.simulate_input("x");
        } else {
            w.simulate_keystrokes("backspace");
        }
        w.update(|win, app| {
            win.draw(app).clear(app);
        });
        if i % 200 == 99 {
            w.update(|_, app| {
                assert_eq!(owner.read(app).component().0.len(), expected.len() + 100)
            });
        }
    });
    w.update(|_, app| assert_eq!(owner.read(app).component().0, expected));
}

struct Panels {
    rows: usize,
    value: u64,
}
impl View for Panels {
    fn body(&self) -> impl View {
        let mut stack = VStack::new();
        for row in 0..self.rows {
            stack = stack.child(Text(format!("row {row}: {}", self.value)));
        }
        stack
    }
}

#[gpui::test]
fn idle(cx: &mut gpui::TestAppContext) {
    theme(cx);
    let (_, w) =
        cx.add_window_view(|_, app| ComponentHost::new(Panels { rows: 60, value: 0 }, app));
    w.update(|win, app| {
        win.draw(app).clear(app);
    });
    measure(60, w, |_, w| {
        w.update(|win, app| {
            win.draw(app).clear(app);
        });
    });
}

#[gpui::test]
fn forced(cx: &mut gpui::TestAppContext) {
    theme(cx);
    let (owner, w) = cx.add_window_view(|_, app| {
        ComponentHost::new(
            Panels {
                rows: 1000,
                value: 0,
            },
            app,
        )
    });
    w.update(|win, app| {
        win.draw(app).clear(app);
    });
    let n = measure(100, w, |_, w| {
        owner.update(w, |host, cx| {
            host.component_mut().value += 1;
            cx.notify();
        });
        w.update(|win, app| {
            win.refresh();
            win.draw(app).clear(app);
        });
    });
    w.update(|_, app| assert_eq!(owner.read(app).component().value, (n + 100) as u64));
}
