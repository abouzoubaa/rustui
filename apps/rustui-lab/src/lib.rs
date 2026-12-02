//! Native performance workloads, using RustUI's public API.
pub mod g0;

#[cfg(all(test, feature = "p2-counters"))]
#[global_allocator]
static ALLOCATOR: bench_metrics::CountingAllocator =
    bench_metrics::CountingAllocator::new(std::alloc::System);
