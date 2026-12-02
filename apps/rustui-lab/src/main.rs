//! Stage G benchmark scenes and compatibility launcher for the Playground.

#[cfg(feature = "p2-counters")]
#[global_allocator]
static ALLOCATOR: bench_metrics::CountingAllocator =
    bench_metrics::CountingAllocator::new(std::alloc::System);

fn main() {
    let args: Vec<_> = std::env::args().skip(1).collect();
    if args.first().is_some_and(|arg| {
        matches!(
            arg.as_str(),
            "--g0-scene" | "--p2-typing" | "--p4-key-script"
        )
    }) {
        if let Err(error) = rustui_lab::g0::run_cli(&args) {
            eprintln!("{error}");
            std::process::exit(1);
        }
    } else {
        rustui_playground::run();
    }
}
