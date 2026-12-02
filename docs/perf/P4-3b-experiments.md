# P4-3b warm typing experiments

This benchmark measures editor and syntax work in a headless Lab process. Native input delivery, presentation, smoothness and battery use are outside its scope.

## Edit types

Run the release headless benchmark with `typing-edit-matrix 20`. Every case starts with 10,000 Rust lines, sets the cursor, warms the editor and measures one scripted key. Set `RUSTUI_P4_MATRIX_DOCUMENTS` to a local output directory to save the exact document pairs and use the `HEADLESS_EDIT` records for the edit offsets and lengths. The location probes insert the same ASCII space at the start, middle and end. The delimiter cases start on a prepared line in the middle of the document. Automatic closing is disabled in this mode so that each key performs the specified insert. The harness checks that the owner and editor reach the expected text, the final scene paints the current revision, and the scheduler has drained runnable work.

Immediate ends at the first built scene containing the edit. Total also includes work caused by the key that completes afterward. Score CPU from plain release runs. Collect Rust allocation requests and requested bytes from the separate counting build. Use a separate allocator observation for the C/native remainder. Subtract Rust's requests and bytes from the same measured interval's intercepted system allocator requests and bytes. Coverage is limited to the intercepted allocation entry points. It excludes purely internal allocations that bypass them.

Replay the exact byte edit against the pinned Rust grammar to inspect Tree-sitter's changed ranges. Count the bytes covered by those ranges separately from bytes supplied by the input callback. A callback can supply a chunk when only part of it is consumed. Neither count measures bytes actually reparsed. Confirm the incremental tree against a fresh parse. See the [syntax backlog](../stage-r/R-BACKLOG.md#r-syntax--coalesce-syntax-work-by-revision) for how to use the split between ordinary and delimiter edits.

### Edit matrix results

| Class | Edit | Immediate CPU ms/key | Total CPU ms/key | Tree-sitter changed bytes |
|---|---|---:|---:|---:|
| Ordinary | Mid-line identifier insert | 0.964 | 3.252 | 0 |
| Ordinary | Newline | 6.231 | 8.581 | 0 |
| Ordinary | Mid-line delete | 0.911 | 3.145 | 0 |
| Ordinary | Space at file start | 0.827 | 2.110 | 0 |
| Ordinary | Space near file middle | 0.944 | 3.317 | 0 |
| Ordinary | Space at file end | 0.801 | 3.333 | 1 |
| Delimiter | Open block comment | 0.867 | 4.301 | 125,184 |
| Delimiter | Close block comment | 0.859 | 14.923 | 125,195 |
| Delimiter | Open string | 0.864 | 4.629 | 2 |
| Delimiter | Close string | 0.869 | 12.221 | 12 |

The string cases kept small reported changed ranges on this fixture despite expensive completion. Use the range data alongside Total work and fallbacks when diagnosing syntax costs.

## Borrowed editor text

Use the plain `typing-warm 2000` benchmark. Compare `RUSTUI_P4_EDITOR_BORROW_TEXT=0` and `=1` using the identical-binary control and AB, BA, AB schedule in the [measurement rules](MEASUREMENT_RULES.md#headless-internal-efficiency-comparisons). Run the counting build for allocations separately. For retained memory use `typing-retention 1000` with one open document and take system allocator snapshots after warmup, after the last key, and after closing and draining the fixture. Keep peak resident memory separate from live heap.

### Recommendation

**ADOPTED by owner for memory traffic.** Rust allocator bytes per key fell from 3.65 MB to 1.99 MB (−45.5%). Retained heap was unchanged. Headless Immediate CPU fell 7.91% (0.038 ms/key). This is a CPU measurement, and screen latency was outside the benchmark. Total CPU fell 2.58%. Both timers qualified on identical-binary A/A. Immediate met the three-pair gain rule. Total fell short of that rule. Set `RUSTUI_P4_EDITOR_BORROW_TEXT=0` to restore the copy path.

| Metric | Median paired change |
|---|---:|
| Immediate CPU per key | −7.91% |
| Immediate p10 wall time | −10.15% |
| Total CPU per key | −2.58% |
| Total p10 wall time | −3.38% |

The counting build measured 3.65 MB → 1.99 MB of Rust allocations per key. After 1,000 successive keys, live heap was 26.13 MB in both arms. See the experiment PR for individual runs, native allocation counts, parser ranges and close-and-drain memory measurements.

## Allocator experiment

**mimalloc DROPPED for Stage P.** The typing and log append trials were NEUTRAL. The remaining paths are untested, so their effect is unknown. The highlighting controls exceeded the time budget for the full matrix. The standard build uses the system allocator. See [PR #207](https://github.com/abouzoubaa/rustui/pull/207).
