// Timing limits for a motion recorder. All durations use microseconds so the
// same trace can be replayed against either display clock without rounding.
pub type Micros = u64;
pub type Frames = u64;

pub const SECOND: Micros = 1_000_000;
pub const MINUTE: Micros = 60 * SECOND;
pub const DISPLAY_HZ: Frames = 120;
pub const REFRESH_PERIOD: Micros = SECOND / DISPLAY_HZ;
pub const SAMPLE_HZ: Frames = 240;
pub const SAMPLE_PERIOD: Micros = SECOND / SAMPLE_HZ;

// A sample belongs to the interval in which it reached the window. Preserve
// the original sample number when a newer position replaces an older one.
pub const WARMUP_SECONDS: Micros = 2;
pub const CAPTURE_SECONDS: Micros = 60;
pub const WARMUP_TIME: Micros = WARMUP_SECONDS * SECOND;
pub const CAPTURE_TIME: Micros = CAPTURE_SECONDS * SECOND;
pub const DISPLAY_SLOTS: Frames = CAPTURE_SECONDS * DISPLAY_HZ;
pub const INPUT_SAMPLES: Frames = CAPTURE_SECONDS * SAMPLE_HZ;

// Use physical pixels in the stored trace. The view uses points and does the
// conversion exactly once, when its bounds or backing scale changes.
pub const BACKING_SCALE: u32 = 2;
pub const VIEW_WIDTH: u32 = 1200;
pub const VIEW_HEIGHT: u32 = 800;
pub const PIXEL_WIDTH: u32 = VIEW_WIDTH * BACKING_SCALE;
pub const PIXEL_HEIGHT: u32 = VIEW_HEIGHT * BACKING_SCALE;
pub const CARD_WIDTH: u32 = 200;
pub const CARD_HEIGHT: u32 = 120;

// Keep scroll distances signed. A positive row index always denotes a row
// below the origin even when its top edge is outside the visible rectangle.
pub const ROW_HEIGHT: i32 = 24;
pub const SCROLL_DISTANCE: i32 = 7200;
pub const ROWS_VISITED: i32 = SCROLL_DISTANCE / ROW_HEIGHT;
pub const FIRST_ROW: i32 = 0;
pub const LAST_ROW: i32 = FIRST_ROW + ROWS_VISITED;

// Leave enough room for the final presentation after the last input arrives.
pub const DRAIN_FRAMES: Frames = 4;
pub const DRAIN_TIME: Micros = DRAIN_FRAMES * REFRESH_PERIOD;
// Keep both clock readings in the exported trace so the reader can compare them later.
