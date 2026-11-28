# P1b — Cargo and nextest library-test timing

The control is the library test group from `scripts/check.sh` on the merged P1 source at `fb57cd5d3`. The candidate runs the same seven library targets with `cargo-nextest 0.9.152`. Both use Rust 1.98.0, locked offline dependencies, the warm shared debug target and each runner's default concurrency. This experiment measures developer test time. The measured interval begins at runner invocation and ends when all tests have exited.

Before timing, compare every package, test name and ignore flag from Cargo's frozen library executables against the nextest inventory. The checkpoint contains 1,875 runnable tests and seven ignored tests. The earlier interrupted nextest run contributes no time, test outcome or pair to this comparison.

Use adjacent A/B and B/A pairs. Measure elapsed time with a monotonic clock. For each completed runner, obtain user and system CPU for its child process tree with `wait4` and cross-check against the change in `RUSAGE_CHILDREN`. Background excludes that process tree, WindowServer and kernel_task. The boundary sampler, thermal checks, 150% ceiling, 15-point balance limit and five-valid-pair requirement are shared with the relative benchmark ticket. Discard any arm that compiles or changes a frozen executable. Accept a runner change only after the tests and the wall-time comparison both qualify.

## Result

**DROPPED.** Cargo remains the runner in `scripts/check.sh`. Both completed nextest runs passed all 1,875 tests and skipped exactly the same seven ignored tests. Two Cargo/nextest pairs qualified. The five-pair wall-time verdict is INCONCLUSIVE. Neither observed pair met the lower-wall-time adoption condition.

| Pair | Order | Runner | Wall seconds | User CPU s | System CPU s | CPU ms/test | Background % | WindowServer % | kernel_task % |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | AB | cargo | 22.603 | 105.918 | 5.105 | 59.212 | 68.72 | 36.78 | 12.86 |
| 1 | AB | nextest | 2086.640 | 597.039 | 3507.053 | 2188.849 | 69.81 | 42.19 | 12.50 |
| 2 | BA | nextest | 2087.109 | 595.636 | 3509.658 | 2189.490 | 69.56 | 42.40 | 12.50 |
| 2 | BA | cargo | 22.548 | 105.568 | 5.120 | 59.034 | 66.20 | 36.07 | 12.88 |

A designates Cargo. B designates nextest in the trial and Cargo in the control. Wall time includes runner discovery, startup and completion. The nextest internal execution summaries were 2,078.632 s and 2,079.092 s. The process-tree CPU measurement includes descendant test processes.

| Comparison | Qualified pairs | Median A / B wall s | Individual paired wall-time changes | Median change | Minimum / maximum | Spread (percentage points) |
|---|---:|---:|---|---:|---:|---:|
| AA | 5/5 | 22.548 / 22.399 | -0.66%, +0.31%, -1.77%, +1.99%, -1.39% | -0.66% | -1.77% / +1.99% | 3.76 |
| AB | 2/5 | 22.576 / 2086.874 | +9131.65%, +9156.21% | +9143.93% | +9131.65% / +9156.21% | 24.56 |

The identical-runner control was NEUTRAL. All measured pairs reported no recorded thermal or performance warning and no recorded CPU power limit. Three control attempts missed the 15-point balance limit. A preflight of 151.23% delayed the first Cargo/nextest pair before either arm launched. The interrupted earlier run contributed no result. Its 23 min 31 s of active measurement counted only toward the two-hour ticket allowance. The next complete pair would have required approximately 35 minutes at the observed times, longer than the remaining allowance.

First 10-second background sample, in percent of one core.

- Google Chrome Helper (Aperitif) (PID 40729), 34.48%.
- Codex (Aperitif) (PID 63244), 17.09%.
- Codex (Aperitif Renderer) (PID 63259), 12.62%.
- Google Chrome Helper (Aperitif Renderer) (PID 69847), 6.16%.
- com.apple.DriverKit-AppleBCMWLAN (PID 768), 0.79%.

## Verification

The frozen inventories matched by package, name and ignore flag before and after timing. All seven binary hashes matched at both ends. The full check passed with 1,875 passed, 7 ignored and 0 failed. Candidate source verification and all nine native Metal proofs passed. No test, CI rule or runner setting changed.
