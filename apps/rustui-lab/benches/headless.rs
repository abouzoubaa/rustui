#[cfg(feature = "p2-counters")]
#[global_allocator]
static ALLOCATOR: bench_metrics::CountingAllocator =
    bench_metrics::CountingAllocator::new(std::alloc::System);

fn main() {
    let args = std::env::args().skip(1).collect::<Vec<_>>();
    match args.as_slice() {
        [path, iterations] => {
            rustui_lab::g0::run_headless_benchmark(path, iterations.parse().unwrap())
        }
        _ => panic!(
            "usage: headless <typing|typing-warm|typing-warm-verify|typing-edit-matrix|typing-newline|typing-enter-warm|typing-enter-oracle|highlight|scroll|log|typing-retention> <iterations>"
        ),
    }
}
