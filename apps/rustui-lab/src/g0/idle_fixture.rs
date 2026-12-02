//! Identical native focus setup for plain and instrumented Lab measurements.
use rustui::gpui::{App, Bounds, Entity, Focusable as _, Pixels, Window};
use rustui::gpui_component::input::InputState;

pub(super) fn active() -> bool {
    #[cfg(feature = "p2-counters")]
    if super::audit::enabled() {
        return true;
    }
    std::env::var_os("RUSTUI_P2_1_SCK_DIR").is_some()
}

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

pub(super) fn bounds(window: &Window, app: &App) -> Option<Bounds<Pixels>> {
    IDLE_FIELD.with_borrow(|field| {
        let field = field.as_ref()?.read(app);
        field.focus_handle(app).is_focused(window).then_some(())?;
        Some(field.cursor_layout()?.0)
    })
}
