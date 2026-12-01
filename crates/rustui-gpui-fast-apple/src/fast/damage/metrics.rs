// Preserve verify-mode mismatch and declared-diff reports.
use std::{sync::OnceLock, time::SystemTime};
fn enabled() -> bool {
    static ENABLED: OnceLock<bool> = OnceLock::new();
    *ENABLED.get_or_init(|| {
        matches!(
            std::env::var("RUSTUI_FRAME_LOG").as_deref(),
            Ok("1" | "buffered")
        )
    })
}

pub(crate) fn mismatch(mode: &'static str, x: usize, y: usize) {
    let epoch_ms = std::time::SystemTime::now()
        .duration_since(SystemTime::UNIX_EPOCH)
        .unwrap_or_default()
        .as_secs_f64()
        * 1000.;
    super::log::line(format_args!(
        "RUSTUI_FRAME_LOG {{\"event\":\"damage_mismatch\",\"mode\":\"{mode}\",\"x\":{x},\"y\":{y},\"cpu_ms\":0.0,\"epoch_ms\":{epoch_ms:.6}}}"
    ));
}

pub(super) fn declared_diff(rectangles: usize) {
    if enabled() {
        let epoch_ms = SystemTime::now()
            .duration_since(SystemTime::UNIX_EPOCH)
            .unwrap_or_default()
            .as_secs_f64()
            * 1000.;
        super::log::line(format_args!(
            "RUSTUI_FRAME_LOG {{\"event\":\"declared_full_diff\",\"rectangles\":{rectangles},\"epoch_ms\":{epoch_ms:.6}}}"
        ));
    }
}
