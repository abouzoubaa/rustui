# Warm-batch headless typing

The headless Lab benchmark measures internal CPU and wall time with GPUI's deterministic test scheduler and native text shaping. The typing workload starts with Lab's 10,000-line Rust document. G5 and draw-first editing must be enabled, and damage must be off.

## Workloads and timing

`typing` is the fresh-context reference. It replays the first key in each independently prepared document. Its existing operation bracket and output remain available. Each `HEADLESS_PHASE` row gives the iteration number followed by setup, warmup, measured-operation bracket, verification, teardown and total wall nanoseconds.

`typing-warm` opens and warms a fresh document once per 200-key batch. It uses the exact key prefix, scheduler seed, theme, viewport, scale and refresh sequence from the P3a typing workload. Every batch starts over at key one. Match the batch length, starting document, executable settings and switches between arms.

Both warm timers start just before key dispatch. **Immediate** ends at the first observed dispatch, scheduler poll or refresh callback boundary where a new scene has been built and contains the editor's current text revision. A synchronous dispatch or callback runs to completion before it can be observed. **Total** includes the P3a frame callbacks and all runnable work from that key, including syntax parsing, highlight publication and observers. Each key settles before sending the next. The shipping draw-first path schedules parsing without the legacy debounce timer. Ordinary virtual time advancement for the fixture's periodic timers happens before the next input.

Each `HEADLESS_WARM_SAMPLE` row gives the batch and key index, Immediate wall nanoseconds and process CPU seconds, Total wall nanoseconds and process CPU seconds, and allocation requests and bytes. In the plain binary, the allocation fields are dashes. Setup, warmup, the batch-end scene comparison, and teardown occur outside key timers. Use the full process runtime when comparing harness throughput.

## Build and qualify

Build the plain and counting executables using the [headless Lab build commands](P4-headless-bench.md#run). Freeze each executable before running it. Use an identical input environment in every arm.

```sh
export RUSTUI_G5_PROFILE=1 RUSTUI_DAMAGE=0 RUSTUI_P4_EDITOR_BORROW_TEXT=0
export RUSTUI_P2_COUNTERS=1
"$counting" typing-warm-verify 2000
unset RUSTUI_P2_COUNTERS
time "$plain" typing 2000
time "$plain" typing-warm 2000
time "$plain" typing-warm 2000
```

The verification command compares each key with a separate untimed P3a execution, including frame, view, layout, prepaint and syntax work counts. It checks the owner and editor text, current painted revision and final scene after each batch. The same diagnostic run reports allocations per key and checks that equivalent batch totals stay within 1% of the first batch, with live Rust heap growth at most 2 MB across ten batches.

For each timer, report the median of the batch CPU-per-key values and the nearest-rank p10 of per-key wall time, alongside wall min, median and p95. Both timers must meet the ±3% identical-binary A/A gate. Compare full process runtime against the fresh-context workload for the same number of measured keys, with a target of at least 3×. The harness comparison uses different edit histories by design.

Use [the measurement rules](MEASUREMENT_RULES.md#headless-internal-efficiency-comparisons) for any subsequent experiment. Attach the run evidence to the PR.
