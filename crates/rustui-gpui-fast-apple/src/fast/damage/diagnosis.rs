// The planner tests observe the same rectangle construction as a real plan.
use super::plan::Area;
#[derive(Default)]
pub(super) struct Trace {
    built: bool,
}
impl Trace {
    #[cfg(any(test, feature = "test-support"))]
    pub fn test_sample() -> Self {
        Self::default()
    }
    #[cfg(any(test, feature = "test-support"))]
    pub fn damage_was_built(&self) -> bool {
        self.built
    }
    pub fn damage(&mut self, areas: &[Area]) {
        self.built |= !areas.is_empty();
    }
}
