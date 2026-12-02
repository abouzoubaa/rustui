//! A named, focused control in each native window class for the release AX probe.
use gpui::{
    AppContext as _, Context, Entity, Focusable as _, IntoElement, ParentElement as _, Render,
    Styled as _, Window, WindowKind, WindowOptions, div,
};
use gpui_component::input::{Input, InputState};

struct Field(Entity<InputState>);

impl Render for Field {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        div()
            .size_full()
            .child(Input::new(&self.0).aria_label("RustUI release focus"))
    }
}

struct MainWindow;

impl Render for MainWindow {
    fn render(&mut self, _: &mut Window, _: &mut Context<Self>) -> impl IntoElement {
        div()
    }
}

fn main() {
    let kind = match std::env::args().nth(1).as_deref() {
        Some("window") => WindowKind::Normal,
        Some("panel") => WindowKind::Floating,
        _ => panic!("expected window or panel"),
    };
    gpui_platform::application().run(move |cx| {
        gpui_component::init(cx);
        cx.activate(true);
        // A floating panel normally takes focus from an application's main
        // window. Give AppKit that same activation context in the probe.
        if matches!(kind, WindowKind::Floating) {
            cx.open_window(WindowOptions::default(), |_, cx| cx.new(|_| MainWindow))
                .expect("open primary window for the floating panel");
        }
        cx.open_window(
            WindowOptions {
                kind,
                ..Default::default()
            },
            |window, cx| {
                let state = cx.new(|cx| InputState::new(window, cx));
                let handle = state.read(cx).focus_handle(cx);
                window.on_next_frame(move |window, cx| {
                    cx.activate(true);
                    window.activate_window();
                    window.focus(&handle, cx);
                });
                let field = cx.new(|_| Field(state));
                cx.new(|cx| gpui_component::Root::new(field, window, cx))
            },
        )
        .expect("open native accessibility proof window");
    });
}
