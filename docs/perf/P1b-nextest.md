# P1b — Cargo and nextest library-test timing

The control is the library test group from `scripts/check.sh` on the merged P1 source at `fb57cd5d3`. The candidate runs the same seven library targets with `cargo-nextest 0.9.152`. Both use Rust 1.98.0, locked offline dependencies, the warm shared debug target and each runner's default concurrency. This experiment measures developer test time. The measured interval begins at runner invocation and ends when all tests have exited.

Before timing, compare every package, test name and ignore flag from Cargo's frozen library executables against the nextest inventory. The checkpoint contains 1,875 runnable tests and seven ignored tests. The earlier interrupted nextest run contributes no time, test outcome or pair to this comparison.

Use adjacent A/B and B/A pairs. Measure elapsed time with a monotonic clock. For each completed runner, obtain user and system CPU for its child process tree with `wait4` and cross-check against the change in `RUSAGE_CHILDREN`. Background excludes that process tree, WindowServer and kernel_task. The boundary sampler, thermal checks, 150% ceiling, 15-point balance limit and five-valid-pair requirement are shared with the relative benchmark ticket. Discard any arm that compiles or changes a frozen executable. Accept a runner change only after the tests and the wall-time comparison both qualify.
