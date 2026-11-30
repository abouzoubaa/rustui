# Headless Lab work benchmarks

This benchmark measures **RustUI’s internal efficiency**. Screen smoothness, input-to-display latency and battery use require separate native measurements.

The executable uses GPUI's deterministic test platform with native text shaping. It opens no macOS window and uses no drawable or screen capture. Turn on the shipping G5 profile and keep damage off. The plain release binary supplies time measurements. A second release build installs the existing counting allocator to record exact allocation and requested-byte deltas for every operation. Allocator timings are excluded from time comparisons.

| Path | Operation | Shared call path |
| --- | --- | --- |
| Typing | One key from the realistic Rust script on Lab’s 10,000-line CodeEditor, followed by the frame callbacks | The P3a fixture and the benchmark call `ScriptedFixture::dispatch` and `finish_frame`. Input flows through GPUI’s normal key dispatch into the Kit input handler. The normal frame request calls GPUI’s layout, prepaint and scene construction. |
| Highlight | Run one queued incremental syntax update after applying an edit | The same editor schedules the Kit draw-first parse and applies its result. The benchmark totals the time and allocations of the edit’s background task polls. Foreground coordination, result application and scene construction run outside those intervals. |
| Scroll | One wheel step on Lab’s 5,000-row list | The P3a fixture and benchmark use the same wheel event through `Window::dispatch_event`, the same Lab list and the same frame callback. |
| Log | Append one row to Lab’s log and build the frame | Both use Lab’s `step` and `NativeSurface::append`, followed by the same normal frame request. |

Each iteration mounts the same workload in a fresh test context with the same scheduler seed, theme, scale, viewport and input state. Setup, warmup, clock advancement, assertions and teardown occur outside the timing bracket. The benchmark still checks that the editor produced the expected text and that the frame paths built a nonempty scene. The P3a budget suite uses the shared workload entry points and verifies its existing exact counts. It keeps its original deterministic text backend so its stored counts stay comparable.

## Run

Use the pinned toolchain. Build the benchmark once in plain release mode and make a frozen copy. For allocation counts, build it again with `p2-counters` and the same allocator vendor fixture used by P3a.

```sh
. scripts/pinned-toolchain.sh
export CARGO_TARGET_DIR="$HOME/.cache/rustui-target"
pinned_cargo bench --no-run -p rustui-lab --bench headless \
  --features headless-bench --locked --offline
budget_sources="$PWD/target/headstart/p3a/vendor"
python3 scripts/check_work_budgets.py --prepare-allocator-sources "$budget_sources"
pinned_cargo --config "source.vendored-sources.directory='$budget_sources'" \
  bench --no-run -p rustui-lab --bench headless \
  --features headless-bench,p2-counters --locked --offline
```

Use the two executable paths printed by Cargo for the plain and counting builds. The runner checks that those paths keep the same file hashes throughout the run.

```sh
python3 scripts/perf/run_headless.py "$plain" "$new_output" --counter-a "$counting"
```

The same runner accepts `--b` for a second frozen executable, `--b-switch` to turn one opt-in switch on for B and `--counter-b` for B's allocation counts. Use `--path` to select affected workloads. [Measurement rules](MEASUREMENT_RULES.md#headless-internal-efficiency-comparisons)
