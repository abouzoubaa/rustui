/// Whether the default macOS latency profile is active. Set RUSTUI_G5_PROFILE=0 to opt out.
#[doc(hidden)]
pub fn fast_g5_profile_enabled() -> bool {
    static ON: std::sync::OnceLock<bool> = std::sync::OnceLock::new();
    cfg!(target_os = "macos")
        && *ON
            .get_or_init(|| std::env::var_os("RUSTUI_G5_PROFILE").is_none_or(|value| value == "1"))
}
