# P1b — Cargo and nextest library-test timing

The control is the library test group from `scripts/check.sh` on the merged P1 source at `fb57cd5d3`. The candidate runs the same seven library targets with `cargo-nextest 0.9.152`. Both use Rust 1.98.0, locked offline dependencies, the warm shared debug target and each runner's default concurrency. This experiment measures developer test time. The measured interval begins at runner invocation and ends when all tests have exited.

Before timing, compare every package, test name and ignore flag from Cargo's frozen library executables against the nextest inventory. The checkpoint contains 1,875 runnable tests and seven ignored tests. The earlier interrupted nextest run contributes no time, test outcome or pair to this comparison.

Use adjacent A/B and B/A pairs. Measure elapsed time with a monotonic clock. For each completed runner, obtain user and system CPU for its child process tree with `wait4` and cross-check against the change in `RUSAGE_CHILDREN`. Background excludes that process tree, WindowServer and kernel_task. The boundary sampler, thermal checks, 150% ceiling, 15-point balance limit and five-valid-pair requirement are the original P1b trial rules. Discard any arm that compiles or changes a frozen executable. Accept a runner change only after the tests and the wall-time comparison both qualify.

## Result

**DROPPED.** Cargo remains the runner in `scripts/check.sh`. All five pairs qualified. Both runners passed 1,875 tests and ignored the same seven in every arm. Median wall time was 22.548 s for Cargo and 2,087.109 s for nextest. The paired wall-time verdict is REGRESSION. Nextest took longer in every pair.

| Pair | Order | Runner | Wall seconds | User CPU s | System CPU s | CPU ms/test | Background % | WindowServer % | kernel_task % |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | AB | cargo | 22.603 | 105.918 | 5.105 | 59.212 | 68.72 | 36.78 | 12.86 |
| 1 | AB | nextest | 2086.640 | 597.039 | 3507.053 | 2188.849 | 69.81 | 42.19 | 12.50 |
| 2 | BA | nextest | 2087.109 | 595.636 | 3509.658 | 2189.490 | 69.56 | 42.40 | 12.50 |
| 2 | BA | cargo | 22.548 | 105.568 | 5.120 | 59.034 | 66.20 | 36.07 | 12.88 |
| 3 | AB | cargo | 22.164 | 103.709 | 5.008 | 57.983 | 68.83 | 36.38 | 13.09 |
| 3 | AB | nextest | 2089.816 | 597.285 | 3495.153 | 2182.633 | 70.93 | 42.26 | 12.39 |
| 4 | BA | nextest | 2090.814 | 596.864 | 3508.648 | 2189.606 | 72.84 | 42.17 | 12.43 |
| 4 | BA | cargo | 22.684 | 105.572 | 5.136 | 59.045 | 70.86 | 35.72 | 17.08 |
| 5 | AB | cargo | 22.180 | 103.925 | 5.012 | 58.100 | 63.16 | 35.41 | 13.09 |
| 5 | AB | nextest | 2084.275 | 595.621 | 3499.061 | 2183.830 | 69.05 | 42.35 | 12.37 |

A designates Cargo. B designates nextest in the trial and Cargo in the control. Wall time includes runner discovery, startup and completion. The process-tree CPU measurement includes descendant test processes.

| Comparison | Qualified pairs | Median A / B wall s | Individual paired wall-time changes | Median change | Minimum / maximum | Spread (percentage points) |
|---|---:|---:|---|---:|---:|---:|
| AA | 5/5 | 22.548 / 22.399 | -0.66%, +0.31%, -1.77%, +1.99%, -1.39% | -0.66% | -1.77% / +1.99% | 3.76 |
| AB | 5/5 | 22.548 / 2087.109 | +9131.65%, +9156.21%, +9328.69%, +9116.96%, +9296.98% | +9156.21% | +9116.96% / +9328.69% | 211.73 |

The identical-runner control was NEUTRAL. All measured pairs reported no recorded thermal or performance warning and no recorded CPU power limit. Three control attempts missed the 15-point balance limit. A preflight of 151.23% delayed the first Cargo/nextest pair before either arm launched. The interrupted earlier run contributed no result. Pairs 3–5 resumed from the two-pair checkpoint with the same frozen binaries and load limits. Both arms of each resumed pair passed their own 10-second preflight. All three pairs qualified on the first attempt.

First 10-second background sample, in percent of one core.

- Google Chrome Helper (Aperitif) (PID 40729), 34.48%.
- Codex (Aperitif) (PID 63244), 17.09%.
- Codex (Aperitif Renderer) (PID 63259), 12.62%.
- Google Chrome Helper (Aperitif Renderer) (PID 69847), 6.16%.
- com.apple.DriverKit-AppleBCMWLAN (PID 768), 0.79%.

## Verification

The frozen inventories matched by package, name and ignore flag before and after timing. All seven binary hashes matched at both ends. The full check passed with 1,875 passed, 7 ignored and 0 failed. Candidate source verification and all nine native Metal proofs passed. No test, CI rule or runner setting changed.
