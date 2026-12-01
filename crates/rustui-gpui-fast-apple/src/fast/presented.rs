// QuartzCore and refresh-slot scheduling share the host clock.
#[link(name = "QuartzCore", kind = "framework")]
unsafe extern "C-unwind" {
    fn CACurrentMediaTime() -> f64;
}
pub(crate) fn observe_phase(window: gpui::WindowId, generation: u64, target: f64) {
    // SAFETY: QuartzCore's host clock has no preconditions.
    gpui::fast_refresh_slot_observe(window, generation, target, unsafe { CACurrentMediaTime() });
}
