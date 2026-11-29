# P2-0 shipping-configuration work audit

The base is the G5 default-profile merge `7cd25563a` on `p-integration`. The runs use the native Cocoa input driver and a release Lab executable with line tables. Display sync is on, damage is off and the frame log is buffered. No optimization is part of this ticket.

## Measurement

| Workload | Fixture and operation |
| --- | --- |
| Typing | 10,000-line Rust editor, alternating character insertion and backspace at 10 keys/s |
| Scroll | 5,000-row virtual list, native wheel steps |
| Hover | Native mouse movement across the string list |
| Drag | Native drag events that update the card position |
| Log | 600 appends in 60 seconds, starting with 1,000 rows |
| Idle | Focused text field, after warmup, without posted events |

The capture runner samples background load for 10 seconds before each workload and during the 60-second measurement. The ceiling is 10% of one core. It applies the exclusions in [MEASUREMENT_RULES.md](MEASUREMENT_RULES.md), records WindowServer and kernel_task separately, and waits 60 seconds between rejected attempts. The initial attempt and three retries bound each workload.

The Lab build feature `p2-counters` installs the existing counting allocator. The ordinary Lab binary compiles out the allocator and audit hooks. Setting `RUSTUI_P2_COUNTERS=1` in the diagnostic build records observations at existing playback wakes. It does not request an extra frame. Allocation deltas include workers and all process work between observations. A wake can cover several draws. Such observations retain their draw count and are excluded from single-frame medians. The report must state how many individual draws were observed this way, particularly when idle.

The Lab records component-host renders, list rows built by the RustUI delegate, log/scroll row handles cloned, and rows requested by the virtual list. GPUI's existing public test counters separately report views built/reused, layout measure calls and layout style writes. Scene payload bytes include the initialized primitive vectors and path vertices of the last rendered scene. Retained primitives contribute to this total. Neither a style write nor a measurement call identifies a unique dirty layout node.

The 2,000 Hz Samply analysis clips samples to the measured window and includes only the Lab PID. Inclusive attribution counts recursive symbols once per sampled stack. Self attribution counts only the leaf. The phase split uses the innermost identifiable phase and preserves unclassified CPU. Frame-recorder phase durations are elapsed time. Main-thread CPU uses Mach thread-time deltas. Total CPU uses the process user and system clocks. For focused idle, a missing blink count permits CPU per second only.

## Reproduction

Build the unshipped diagnostic binary with the pinned compiler, `--release --features p2-counters`, line tables, and the native Lab input helper linked at launch. Run `python3 scripts/perf/run_p2_audit.py <diagnostic-binary> <new-output-directory>`. The runner validates the native workload, stores each attempt and its configuration fingerprint, and records to a separate directory per scene. For a qualified scene, run `python3 scripts/perf/p2_profile.py <scene-directory>` to obtain CPU, counter coverage and the top self and inclusive functions.

## Capture results

**Zero of six workloads captured.** All four 10-second preflight windows for typing exceeded the ceiling, so the runner stopped before launching Lab or Samply. No thermal warning, performance warning or CPU speed limit was reported. The percentages below use one core as the denominator.

| Typing preflight | Qualifying background | WindowServer, excluded | kernel_task, excluded | Codex and its processes, excluded |
| --- | ---: | ---: | ---: | ---: |
| Initial | 177.66% | 47.30% | 18.59% | 30.31% |
| Retry 1 | 148.67% | 47.29% | 18.58% | 30.00% |
| Retry 2 | 150.25% | 47.59% | 18.59% | 29.51% |
| Retry 3 | 177.34% | 46.62% | 18.61% | 27.73% |

In the initial window the largest background processes were syspolicyd (66.28%), Google Chrome Helper (32.49%), mds (23.75%), contextstored (16.69%) and mds_stores (10.04%). Chrome Helper alone exceeded the ceiling in every window.

## What the audit can establish so far

| Question | Evidence available | Still to measure |
| --- | --- | --- |
| Two draws per native operation | The runner records actual draws and handled input versions separately. | Frequency of a second draw and the visible change it carries in each workload. Draw count alone cannot establish redundancy. |
| Full fold walk on every edit | The Kit fold cache has a path that returns zero visited tree nodes for eligible edits. The existing `g53_fold_cache` record includes visited nodes for accepted worker results. | Frequency and cost on native edits in the shipping configuration. |
| Caret blink | The focused idle fixture uses the normal text field and adds no audit frame request. | Views rendered, frame cost per blink and a reliable blink count. |
| Row hover | The diagnostic build counts calls that actually build a string list row. | Rows built per handled hover change and how many visibly changed. |
| Log append | `NativeSurface::render` clones the entire vector of shared line handles before the virtual list asks for a visible range. The counters distinguish cloned handles from built rows. | Render frequency, cloned handles, rows built and avoidable CPU per append. |

The public layout statistics count measure calls and style writes. Exact counts of individual elements prepainted, uniquely dirty/computed layout nodes, and state-changed views across GPUI layers are still missing. Scene payload measures primitives present after a draw, including replay, and cannot by itself count freshly built primitives. Ordinary Lab builds contain no counting allocator. In the dedicated diagnostic build the allocator is installed at process start; use an ordinary build for uninstrumented CPU baselines.

There are no shipping-configuration CPU measurements per operation, top-function tables or defensible savings estimates from this run. The ranking and three optimization tickets are pending qualified captures. No optimization was implemented.
