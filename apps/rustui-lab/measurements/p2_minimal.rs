// Standalone unshipped Lab fixture. Both roots run in the same executable.
use gpui::{
    App, AppContext as _, Context, IntoElement as _, ParentElement as _, Styled as _, Window,
    WindowHandle,
};
use rustui::{
    runtime::component_host::ComponentHost,
    view::{EmptyView, RenderContext, View},
};
use std::{
    cell::Cell,
    path::PathBuf,
    rc::Rc,
    time::{Duration, Instant, SystemTime, UNIX_EPOCH},
};

#[path = "../src/g0/cpu.rs"]
mod cpu;
#[path = "../../latency-ref/native_input.rs"]
mod native_input;

#[derive(Clone)]
struct Quad(Rc<Cell<bool>>);
impl Quad {
    fn element(&self) -> gpui::AnyElement {
        let surface = gpui::div()
            .size_full()
            .flex()
            .items_center()
            .justify_center()
            .bg(gpui::rgb(0));
        if self.0.get() {
            surface
                .child(
                    gpui::div()
                        .w(gpui::px(2.))
                        .h(gpui::px(20.))
                        .bg(gpui::rgb(0xff0000)),
                )
                .into_any_element()
        } else {
            surface.into_any_element()
        }
    }
}
impl gpui::Render for Quad {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl gpui::IntoElement {
        self.element()
    }
}
impl View for Quad {
    fn body(&self) -> impl View {
        EmptyView
    }
    fn into_element(&self, _: &mut RenderContext<'_>) -> gpui::AnyElement {
        self.element()
    }
}

fn epoch() -> f64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap()
        .as_secs_f64()
        * 1000.
}

fn run<V: gpui::Render>(
    app: &mut App,
    handle: WindowHandle<V>,
    visible: Rc<Cell<bool>>,
    directory: PathBuf,
    seconds: u64,
) {
    app.activate(true);
    app.spawn(async move |cx| {
        cx.background_executor().timer(Duration::from_secs(2)).await;
        let (width, height, scale) = handle
            .update(cx, |_, window, _| {
                let size = window.viewport_size();
                (f32::from(size.width), f32::from(size.height), window.scale_factor())
            })
            .unwrap();
        assert_eq!((width, height, scale), (1200., 800., 2.));
        let region = format!("{} 1200 800 2", std::process::id());
        std::fs::write(directory.join("region"), region).unwrap();
        let deadline = Instant::now() + Duration::from_secs(25);
        while !directory.join("ready").exists() {
            assert!(Instant::now() < deadline, "SCK observer not ready");
            cx.background_executor().timer(Duration::from_millis(25)).await;
        }
        cx.background_executor().timer(Duration::from_secs(1)).await;

        let background = cpu::Background::start().unwrap();
        let mut changes = Vec::with_capacity((seconds * 2) as usize);
        let start_cpu = cpu::Snapshot::take().unwrap();
        let (start_mach, start_epoch) = (gpui::fast_latency_tick(), epoch());
        native_input::cpu_boundary(0);
        let start = Instant::now();
        for i in 0..seconds * 2 {
            let at = Duration::from_millis(250 + 500 * i);
            cx.background_executor().timer(at.saturating_sub(start.elapsed())).await;
            handle
                .update(cx, |_, _, ctx| {
                    visible.set(!visible.get());
                    changes.push(gpui::fast_latency_tick());
                    ctx.notify();
                })
                .unwrap();
        }
        cx.background_executor()
            .timer(Duration::from_secs(seconds).saturating_sub(start.elapsed()))
            .await;
        native_input::cpu_boundary(1);
        let (end_mach, end_epoch) = (gpui::fast_latency_tick(), epoch());
        let (user, sys) = start_cpu.elapsed(cpu::Snapshot::take().unwrap());
        if let Some(load) = background {
            load.finish(user + sys).unwrap();
        }
        eprintln!("RUSTUI_G0_LOG {{\"event\":\"start\",\"scale\":{scale},\"width\":{width},\"height\":{height},\"epoch_ms\":{start_epoch},\"mach\":{start_mach}}}");
        eprintln!("RUSTUI_G0_LOG {{\"event\":\"end\",\"valid\":true,\"epoch_ms\":{end_epoch},\"mach\":{end_mach},\"ticks\":{},\"cpu_user_s\":{user},\"cpu_sys_s\":{sys}}}", changes.len());
        for tick in changes {
            eprintln!("P2_CHANGE {tick}");
        }
        cx.update(|app| app.quit());
    }).detach();
}

fn main() {
    let arm = std::env::args().nth(1).unwrap();
    if arm == "--probe" {
        return;
    }
    let directory = PathBuf::from(std::env::var_os("RUSTUI_P2_1_SCK_DIR").unwrap());
    let seconds = std::env::args().nth(2).unwrap().parse().unwrap();
    gpui_platform::application().run(move |cx| {
        let options = gpui::WindowOptions {
            window_bounds: Some(gpui::WindowBounds::centered(
                gpui::size(gpui::px(1200.), gpui::px(800.)),
                cx,
            )),
            titlebar: None,
            ..Default::default()
        };
        let visible = Rc::new(Cell::new(false));
        let root = Quad(visible.clone());
        match arm.as_str() {
            "bare" => {
                let handle = cx.open_window(options, |_, cx| cx.new(|_| root)).unwrap();
                run(cx, handle, visible, directory, seconds);
            }
            "host" => {
                rustui::gpui_component::init(cx);
                let handle = cx
                    .open_window(options, |_, cx| cx.new(|ctx| ComponentHost::new(root, ctx)))
                    .unwrap();
                run(cx, handle, visible, directory, seconds);
            }
            _ => panic!("expected bare or host"),
        }
    });
}
