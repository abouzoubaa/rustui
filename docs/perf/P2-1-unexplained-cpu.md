# P2-1 · Where process CPU goes

**The sole estimated saving above 5% came from the alternating insert/delete fixture. The ticket is deferred.** In the native typing fixture, 267 edits returned to text whose highlighting had already been installed. Preparing that result again cost 0.610 CPU ms per key, averaged over all 599 keys. Reusing the previous result could save about 0.50 ms/key on this workload. For caret blink and drag, the largest self-time category was the kernel, and neither trace identified redundant work worth 5% of process CPU. All eleven captures qualified on their first attempt, all were labelled loaded, and the Mac reported no thermal throttling.

## What was measured

Each capture ran for 60 seconds at 1200 × 800 points and 2× scale. The shipping G5 profile was enabled, display sync was on, damage was off, and frame logging was buffered. Workloads were native Cocoa typing in the 10,000-line Rust editor, a focused blinking caret and card drag. The denominator is a completed key, visible caret transition, handled drag move or screen-confirmed quad change. All totals use getrusage(RUSAGE_SELF) user plus system time across the measured window, divided by that count.

The Lab release builds used the same compiler, source, optimization, native input helper and buffered flags. The diagnostic binary enabled p2-counters and the counting allocator. The plain and Samply runs used the same executable. Conditions rotated by workload. Every capture followed the 60-second first-launch settling interval and normal warmup. The caret stayed focused at both measurement boundaries and received zero inputs during each idle window. A separate ScreenCaptureKit observer counted visible blinks from changes confined to the caret. For the minimal controls it counted changes in the displayed quad. Observer CPU was outside the measured PID. Future optimization tickets require five matched pairs and the 10% background ceiling. [Measurement rules](MEASUREMENT_RULES.md)

## A · Measurement overhead

| Workload | Plain ms/op | Plain + Samply ms/op | Diagnostic ms/op | Profiler Δ | Probes + allocator Δ | Operations, plain / sampled / diagnostic |
| --- | --- | --- | --- | --- | --- | --- |
| Typing | 9.052 | 8.114 | 8.994 | -0.938 | -0.058 | 599 / 599 / 599 |
| Caret blink | 2.934 | 2.804 | 3.824 | -0.130 | 0.890 | 115 / 115 / 116 |
| Drag | 2.414 | 2.196 | 2.454 | -0.218 | 0.040 | 6218 / 6282 / 6252 |

The overhead columns measure the change inside the app process. Samply’s own CPU is outside that denominator. There was one capture per condition and workload, so a negative difference includes run-to-run variation and supplies no evidence of an instrumentation speedup.

## B · Exclusive self CPU

Samply recorded the measured PID at 2,000 Hz. Each on-CPU interval charges its leaf once, prorated only across a measurement boundary. Weights were never rescaled to force agreement. The signed residual is process CPU minus the sum of sampled leaves. Inline executable frames use matching dSYM files. CPU observed with a syscall at the leaf does not measure elapsed time spent waiting.

| CPU ms/operation | Typing | Caret blink | Drag | Bare GPUI | Empty RustUI host |
| --- | --- | --- | --- | --- | --- |
| AppKit | 0.189 | 0.012 | 0.032 | 0.000 | 0.002 |
| QuartzCore/CoreAnimation | 0.068 | 0.034 | 0.024 | 0.004 | 0.007 |
| Metal/AGX | 0.190 | 0.145 | 0.057 | 0.041 | 0.111 |
| CoreFoundation/run loop | 0.215 | 0.029 | 0.035 | 0.006 | 0.008 |
| libdispatch | 0.028 | 0.004 | 0.011 | 0.006 | 0.005 |
| objc runtime | 0.248 | 0.032 | 0.055 | 0.017 | 0.047 |
| malloc | 0.274 | 0.065 | 0.056 | 0.004 | 0.024 |
| kernel/syscalls | 3.218 | 2.046 | 1.435 | 2.190 | 1.622 |
| GPUI Fast | 0.406 | 0.096 | 0.077 | 0.031 | 0.039 |
| GPUI Kit | 0.108 | 0.009 | 0.002 | 0.000 | 0.000 |
| RustUI | 0.010 | 0.002 | 0.000 | 0.000 | 0.001 |
| Lab | 0.002 | 0.000 | 0.001 | 0.000 | 0.000 |
| tree-sitter | 1.096 | 0.000 | 0.000 | 0.000 | 0.000 |
| Rust std/core | 0.729 | 0.130 | 0.089 | 0.019 | 0.047 |
| other static library | 0.300 | 0.040 | 0.040 | 0.011 | 0.020 |
| other system library | 0.925 | 0.143 | 0.250 | 0.044 | 0.070 |
| unresolved | 0.107 | 0.010 | 0.033 | 0.000 | 0.005 |
| Sampled self sum | 8.114 | 2.798 | 2.196 | 2.373 | 2.008 |
| Signed residual | -0.000 | 0.006 | -0.000 | 0.003 | 0.001 |
| Residual / process | -0.00% | +0.20% | -0.00% | +0.13% | +0.07% |
| Process CPU | 8.114 | 2.804 | 2.196 | 2.376 | 2.010 |

The largest absolute accounting residual was 0.20%. Symbol resolution is a separate uncertainty. Even adding the unresolved leaf weight to the absolute accounting gap leaves at most 1.51% of process CPU without a library assignment. Two syscall leaves, `__workq_kernreturn` and `mach_msg2_trap`, accounted for 2.935 ms/key, 1.952 ms/blink and 1.343 ms/drag move in the former Other bucket. Call stacks show where on-CPU time accumulated. Identifying an unnecessary wake would require showing which wake could be suppressed while preserving the observed output.

The same leaf charges grouped by the executing thread’s role are below. Shared Darwin workqueue threads can run different roles. The per-TID appendix names each recorded thread and its mix. Zero means no sampled stack identified the role.

| Role, ms/op | Typing | Caret blink | Drag | Bare GPUI | Empty RustUI host |
| --- | --- | --- | --- | --- | --- |
| main | 4.882 | 1.498 | 1.396 | 0.979 | 0.798 |
| highlighter/parse | 1.342 | 0.000 | 0.000 | 0.000 | 0.000 |
| Metal/AGX | 0.002 | 0.001 | 0.001 | 0.002 | 0.001 |
| libdispatch/workqueue | 1.571 | 1.165 | 0.792 | 1.380 | 1.203 |
| timers | 0.002 | 0.001 | 0.000 | 0.000 | 0.000 |
| AppKit event thread | 0.305 | 0.127 | 0.000 | 0.001 | 0.001 |
| other | 0.010 | 0.005 | 0.007 | 0.012 | 0.006 |

## C · Matched minimal frames

Both roots run in one frozen executable. They share the same GPUI application, timer, window, renderer and element constructor. The bare root implements GPUI Render directly. The Lab root uses the actual RustUI ComponentHost with an otherwise empty View. Each toggles the same centered 2 × 20 pt quad every 500 ms. The observer detects the 4 × 40 device-pixel quad in the WindowServer image and checks the state in each individual toggle interval. Unique drawable commits count submissions per toggle. Draw-buffer completions independently confirm the window total. Each toggle must build, submit and display exactly once for the comparison to qualify.

| Arm | Changes | Built | Coalesced / missed | GPU submissions | SCK complete / displayed changes | CPU ms/presented change |
| --- | --- | --- | --- | --- | --- | --- |
| Bare GPUI | 120 | 120 | 0 / 0 | 120 | 2402 / 120 | 2.376 |
| Empty RustUI host | 120 | 120 | 0 / 0 | 120 | 2440 / 120 | 2.010 |

Both arms displayed all 120 transitions. ScreenCaptureKit also delivered images whose quad state repeated. Those images are included in the “SCK complete” column. Each arm received 120 drawable-presented callbacks, of which 119 supplied a positive Metal display timestamp. The visible-state count uses ScreenCaptureKit throughout. The empty host used 0.366 fewer CPU ms per displayed change in these two runs. This comparison supplies no evidence of avoidable RustUI host CPU at this cadence.

## D · Typing state update

The plain profiled binary attributed 1.785 CPU ms/key to the state-update phase, compared with 1.812 in P2-0’s diagnostic binary. The nearest identifiable phase assigns the stack to State. Only the innermost symbol receives its self charge.

| Rank | Self symbol | Source | CPU ms/key |
| --- | --- | --- | --- |
| 1 | `ts_subtree_get_changed_ranges` | vendor/tree-sitter-0.27.1/src/get_changed_ranges.c:413 | 0.211 |
| 2 | `iterator_descend` | vendor/tree-sitter-0.27.1/src/get_changed_ranges.c:246 | 0.205 |
| 3 | `ts_query_cursor__advance` | vendor/tree-sitter-0.27.1/src/query.c:4033 | 0.147 |
| 4 | `ts_tree_cursor_child_iterator_next` | vendor/tree-sitter-0.27.1/src/tree_cursor.c:65 | 0.099 |
| 5 | `iterator_advance` | vendor/tree-sitter-0.27.1/src/get_changed_ranges.c:293 | 0.088 |
| 6 | `ts_subtree_summarize_children` | vendor/tree-sitter-0.27.1/src/subtree.c:349 | 0.077 |
| 7 | `_platform_memmove` | /usr/lib/system/libsystem_platform.dylib | 0.070 |
| 8 | `ts_tree_cursor_current_status` | vendor/tree-sitter-0.27.1/src/tree_cursor.c:506 | 0.055 |
| 9 | `ts_parser_parse` | vendor/tree-sitter-0.27.1/src/parser.c:2124 | 0.047 |
| 10 | `ts_tree_cursor_goto_first_child_internal` | vendor/tree-sitter-0.27.1/src/tree_cursor.c:195 | 0.026 |

## E · What could change

The table allocates each sampled leaf to one class. “Removable” requires an identified repeat of work with a usable earlier result. The typing estimate includes only background computation between a confirmed edit and installation of its highlighted result. No separately removable RustUI-owned cost met that test.

“Reducible by doing less” covers application work and identifiable system calls under drawing, scheduling or submission. Savings would require eliminating a specific operation while preserving visible output. Unresolved instructions are included here only as work conditional on the operation running. They contribute zero to the proposed saving. “OS/driver-fixed” means observed system work for which this trace supplies no bypass at the recorded cadence. It is a classification of this run, not a hardware lower bound. The signed residual is unsampled CPU and has no assigned class.

| Class, CPU ms/op | Typing | Caret blink | Drag | Bare GPUI | Empty RustUI host |
| --- | --- | --- | --- | --- | --- |
| REMOVABLE-RustUI | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 |
| REMOVABLE-GPUI | 0.610 | 0.000 | 0.000 | 0.000 | 0.000 |
| REDUCIBLE-by-doing-less | 2.874 | 0.708 | 0.455 | 0.148 | 0.378 |
| OS/driver-fixed | 4.630 | 2.090 | 1.741 | 2.225 | 1.631 |
| Signed accounting residual | -0.000 | 0.006 | -0.000 | 0.003 | 0.001 |

The same class totals are broken down below by library and by executing thread role. Both views count the same samples. All values are CPU ms per operation.

<details><summary>Typing · class of each library and thread role</summary>

| Source of self time | REMOVABLE-RustUI | REMOVABLE-GPUI | REDUCIBLE-by-doing-less | OS/driver-fixed |
| --- | --- | --- | --- | --- |
| Library · AppKit | 0.000 | 0.000 | 0.000 | 0.189 |
| Library · QuartzCore/CoreAnimation | 0.000 | 0.000 | 0.023 | 0.045 |
| Library · Metal/AGX | 0.000 | 0.000 | 0.188 | 0.001 |
| Library · CoreFoundation/run loop | 0.000 | 0.000 | 0.004 | 0.211 |
| Library · libdispatch | 0.000 | 0.000 | 0.010 | 0.018 |
| Library · objc runtime | 0.000 | 0.000 | 0.047 | 0.201 |
| Library · malloc | 0.000 | 0.030 | 0.244 | 0.000 |
| Library · kernel/syscalls | 0.000 | 0.000 | 0.106 | 3.112 |
| Library · GPUI Fast | 0.000 | 0.000 | 0.406 | 0.000 |
| Library · GPUI Kit | 0.000 | 0.005 | 0.103 | 0.000 |
| Library · RustUI | 0.000 | 0.000 | 0.010 | 0.000 |
| Library · Lab | 0.000 | 0.000 | 0.002 | 0.000 |
| Library · tree-sitter | 0.000 | 0.503 | 0.592 | 0.000 |
| Library · Rust std/core | 0.000 | 0.021 | 0.708 | 0.000 |
| Library · other static library | 0.000 | 0.040 | 0.260 | 0.000 |
| Library · other system library | 0.000 | 0.011 | 0.062 | 0.852 |
| Library · unresolved | 0.000 | 0.000 | 0.107 | 0.000 |
| Thread role · main | 0.000 | 0.000 | 2.158 | 2.724 |
| Thread role · highlighter/parse | 0.000 | 0.610 | 0.703 | 0.030 |
| Thread role · Metal/AGX | 0.000 | 0.000 | 0.001 | 0.000 |
| Thread role · libdispatch/workqueue | 0.000 | 0.000 | 0.004 | 1.567 |
| Thread role · timers | 0.000 | 0.000 | 0.000 | 0.001 |
| Thread role · AppKit event thread | 0.000 | 0.000 | 0.007 | 0.298 |
| Thread role · other | 0.000 | 0.000 | 0.000 | 0.010 |

</details>

<details><summary>Caret blink · class of each library and thread role</summary>

| Source of self time | REMOVABLE-RustUI | REMOVABLE-GPUI | REDUCIBLE-by-doing-less | OS/driver-fixed |
| --- | --- | --- | --- | --- |
| Library · AppKit | 0.000 | 0.000 | 0.000 | 0.012 |
| Library · QuartzCore/CoreAnimation | 0.000 | 0.000 | 0.032 | 0.002 |
| Library · Metal/AGX | 0.000 | 0.000 | 0.145 | 0.000 |
| Library · CoreFoundation/run loop | 0.000 | 0.000 | 0.018 | 0.011 |
| Library · libdispatch | 0.000 | 0.000 | 0.001 | 0.004 |
| Library · objc runtime | 0.000 | 0.000 | 0.018 | 0.015 |
| Library · malloc | 0.000 | 0.000 | 0.065 | 0.000 |
| Library · kernel/syscalls | 0.000 | 0.000 | 0.086 | 1.960 |
| Library · GPUI Fast | 0.000 | 0.000 | 0.096 | 0.000 |
| Library · GPUI Kit | 0.000 | 0.000 | 0.009 | 0.000 |
| Library · RustUI | 0.000 | 0.000 | 0.002 | 0.000 |
| Library · Lab | 0.000 | 0.000 | 0.000 | 0.000 |
| Library · tree-sitter | 0.000 | 0.000 | 0.000 | 0.000 |
| Library · Rust std/core | 0.000 | 0.000 | 0.130 | 0.000 |
| Library · other static library | 0.000 | 0.000 | 0.040 | 0.000 |
| Library · other system library | 0.000 | 0.000 | 0.057 | 0.087 |
| Library · unresolved | 0.000 | 0.000 | 0.010 | 0.000 |
| Thread role · main | 0.000 | 0.000 | 0.707 | 0.791 |
| Thread role · highlighter/parse | 0.000 | 0.000 | 0.000 | 0.000 |
| Thread role · Metal/AGX | 0.000 | 0.000 | 0.000 | 0.001 |
| Thread role · libdispatch/workqueue | 0.000 | 0.000 | 0.001 | 1.164 |
| Thread role · timers | 0.000 | 0.000 | 0.000 | 0.001 |
| Thread role · AppKit event thread | 0.000 | 0.000 | 0.000 | 0.127 |
| Thread role · other | 0.000 | 0.000 | 0.000 | 0.005 |

</details>

<details><summary>Drag · class of each library and thread role</summary>

| Source of self time | REMOVABLE-RustUI | REMOVABLE-GPUI | REDUCIBLE-by-doing-less | OS/driver-fixed |
| --- | --- | --- | --- | --- |
| Library · AppKit | 0.000 | 0.000 | 0.000 | 0.032 |
| Library · QuartzCore/CoreAnimation | 0.000 | 0.000 | 0.005 | 0.019 |
| Library · Metal/AGX | 0.000 | 0.000 | 0.056 | 0.001 |
| Library · CoreFoundation/run loop | 0.000 | 0.000 | 0.004 | 0.031 |
| Library · libdispatch | 0.000 | 0.000 | 0.005 | 0.007 |
| Library · objc runtime | 0.000 | 0.000 | 0.014 | 0.041 |
| Library · malloc | 0.000 | 0.000 | 0.056 | 0.000 |
| Library · kernel/syscalls | 0.000 | 0.000 | 0.054 | 1.381 |
| Library · GPUI Fast | 0.000 | 0.000 | 0.077 | 0.000 |
| Library · GPUI Kit | 0.000 | 0.000 | 0.002 | 0.000 |
| Library · RustUI | 0.000 | 0.000 | 0.000 | 0.000 |
| Library · Lab | 0.000 | 0.000 | 0.001 | 0.000 |
| Library · tree-sitter | 0.000 | 0.000 | 0.000 | 0.000 |
| Library · Rust std/core | 0.000 | 0.000 | 0.089 | 0.000 |
| Library · other static library | 0.000 | 0.000 | 0.040 | 0.000 |
| Library · other system library | 0.000 | 0.000 | 0.019 | 0.231 |
| Library · unresolved | 0.000 | 0.000 | 0.033 | 0.000 |
| Thread role · main | 0.000 | 0.000 | 0.452 | 0.944 |
| Thread role · highlighter/parse | 0.000 | 0.000 | 0.000 | 0.000 |
| Thread role · Metal/AGX | 0.000 | 0.000 | 0.000 | 0.000 |
| Thread role · libdispatch/workqueue | 0.000 | 0.000 | 0.002 | 0.790 |
| Thread role · timers | 0.000 | 0.000 | 0.000 | 0.000 |
| Thread role · AppKit event thread | 0.000 | 0.000 | 0.000 | 0.000 |
| Thread role · other | 0.000 | 0.000 | 0.000 | 0.007 |

</details>

<details><summary>Bare GPUI · class of each library and thread role</summary>

| Source of self time | REMOVABLE-RustUI | REMOVABLE-GPUI | REDUCIBLE-by-doing-less | OS/driver-fixed |
| --- | --- | --- | --- | --- |
| Library · AppKit | 0.000 | 0.000 | 0.000 | 0.000 |
| Library · QuartzCore/CoreAnimation | 0.000 | 0.000 | 0.003 | 0.001 |
| Library · Metal/AGX | 0.000 | 0.000 | 0.041 | 0.000 |
| Library · CoreFoundation/run loop | 0.000 | 0.000 | 0.002 | 0.004 |
| Library · libdispatch | 0.000 | 0.000 | 0.003 | 0.003 |
| Library · objc runtime | 0.000 | 0.000 | 0.005 | 0.012 |
| Library · malloc | 0.000 | 0.000 | 0.004 | 0.000 |
| Library · kernel/syscalls | 0.000 | 0.000 | 0.014 | 2.176 |
| Library · GPUI Fast | 0.000 | 0.000 | 0.031 | 0.000 |
| Library · GPUI Kit | 0.000 | 0.000 | 0.000 | 0.000 |
| Library · RustUI | 0.000 | 0.000 | 0.000 | 0.000 |
| Library · Lab | 0.000 | 0.000 | 0.000 | 0.000 |
| Library · tree-sitter | 0.000 | 0.000 | 0.000 | 0.000 |
| Library · Rust std/core | 0.000 | 0.000 | 0.019 | 0.000 |
| Library · other static library | 0.000 | 0.000 | 0.011 | 0.000 |
| Library · other system library | 0.000 | 0.000 | 0.016 | 0.029 |
| Library · unresolved | 0.000 | 0.000 | 0.000 | 0.000 |
| Thread role · main | 0.000 | 0.000 | 0.143 | 0.835 |
| Thread role · highlighter/parse | 0.000 | 0.000 | 0.000 | 0.000 |
| Thread role · Metal/AGX | 0.000 | 0.000 | 0.001 | 0.000 |
| Thread role · libdispatch/workqueue | 0.000 | 0.000 | 0.004 | 1.376 |
| Thread role · timers | 0.000 | 0.000 | 0.000 | 0.000 |
| Thread role · AppKit event thread | 0.000 | 0.000 | 0.000 | 0.001 |
| Thread role · other | 0.000 | 0.000 | 0.000 | 0.012 |

</details>

<details><summary>Empty RustUI host · class of each library and thread role</summary>

| Source of self time | REMOVABLE-RustUI | REMOVABLE-GPUI | REDUCIBLE-by-doing-less | OS/driver-fixed |
| --- | --- | --- | --- | --- |
| Library · AppKit | 0.000 | 0.000 | 0.000 | 0.002 |
| Library · QuartzCore/CoreAnimation | 0.000 | 0.000 | 0.006 | 0.002 |
| Library · Metal/AGX | 0.000 | 0.000 | 0.111 | 0.000 |
| Library · CoreFoundation/run loop | 0.000 | 0.000 | 0.001 | 0.007 |
| Library · libdispatch | 0.000 | 0.000 | 0.004 | 0.001 |
| Library · objc runtime | 0.000 | 0.000 | 0.043 | 0.004 |
| Library · malloc | 0.000 | 0.000 | 0.024 | 0.000 |
| Library · kernel/syscalls | 0.000 | 0.000 | 0.052 | 1.570 |
| Library · GPUI Fast | 0.000 | 0.000 | 0.039 | 0.000 |
| Library · GPUI Kit | 0.000 | 0.000 | 0.000 | 0.000 |
| Library · RustUI | 0.000 | 0.000 | 0.001 | 0.000 |
| Library · Lab | 0.000 | 0.000 | 0.000 | 0.000 |
| Library · tree-sitter | 0.000 | 0.000 | 0.000 | 0.000 |
| Library · Rust std/core | 0.000 | 0.000 | 0.047 | 0.000 |
| Library · other static library | 0.000 | 0.000 | 0.020 | 0.000 |
| Library · other system library | 0.000 | 0.000 | 0.026 | 0.045 |
| Library · unresolved | 0.000 | 0.000 | 0.005 | 0.000 |
| Thread role · main | 0.000 | 0.000 | 0.372 | 0.426 |
| Thread role · highlighter/parse | 0.000 | 0.000 | 0.000 | 0.000 |
| Thread role · Metal/AGX | 0.000 | 0.000 | 0.001 | 0.000 |
| Thread role · libdispatch/workqueue | 0.000 | 0.000 | 0.005 | 1.198 |
| Thread role · timers | 0.000 | 0.000 | 0.000 | 0.000 |
| Thread role · AppKit event thread | 0.000 | 0.000 | 0.000 | 0.001 |
| Thread role · other | 0.000 | 0.000 | 0.000 | 0.006 |

</details>

## F · Fix tickets and deferred micro work

### Restore the preceding highlighting result on an exact inverse edit

**DEFERRED — benchmark artifact: the typing workload alternates insert/delete and restores identical text; re-evaluate only on a realistic typing workload.**

**Expected saving: approximately 0.50 process CPU ms/key (5.5% of the unprofiled 9.052 ms/key).** The native fixture alternates inserting an ASCII `x` and deleting it. The analysis required a single matching edit and completed highlight for three consecutive input versions. It counted 267 returns to the earlier text. Across those windows, the background highlighting call path used 0.610 ms/key, including 0.503 in tree-sitter. Both figures use **all 599 keys** as the denominator. Cancelled or ambiguous edits, main-thread installation, syscall leaves and unresolved leaves contribute nothing to the estimate. The estimate reserves the remaining 0.107 ms/key for validation and restoration. A saving of 5% would require that cost to stay below 0.158 ms/key. These observations apply to immediate inverse edits. They do not establish a benefit for a continuous stream of novel text.

**Candidate GPUI Kit patch.** Under `RUSTUI_P2_RESTORE_EDIT_SNAPSHOT=1`, retain one preceding accepted immutable result with its parse tree, injection layers, fold ranges and visible highlight spans. Restore only on the exact inverse byte edit at the same location and revision lineage, with compatible grammar, query, visible range and presentation inputs. Text length alone is never a valid cache key. Preserve edit callbacks, binding updates and stale-worker rejection. Recompute whenever those invariants cannot be established. The switch would default off.

**Oracle and measurement.** Compare final text, parse tree, injections, visible colours, folds and observer events to fresh recomputation for insert/delete inverses, ordinary novel edits, paste, Unicode, undo/redo, IME composition, changed language/query/theme/viewport and out-of-order worker completion. Measure five alternating adjacent off/on pairs with the 10% background ceiling. Include a nonrepeating typing control and report total process CPU/key plus the measured restore rate and added memory. No optimization was implemented in P2-1.

### Deferred micro work

- Changed-range queries sampled under injection and fold preparation cost 0.308 and 0.218 ms/key. If one identical query could serve both, eliminating the second would save at most 0.218 ms/key, 2.4% of unprofiled typing CPU. These costs overlap the proposed ticket.
- REUSE_LIST_SOURCE, REUSE_LITERAL_LABELS and REUSE_UNCHANGED_ROWS remain deferred at approximately 0.2 ms per hover move for the group. Their evidence is from the [P2-0 audit](P2-0-work-audit.md).
- The 0.890 ms/blink diagnostic-minus-plain difference applies to the instrumented build. No shipping fix follows from it. The minimal control also supplies no candidate host fix. The large workqueue-return and Mach-message self costs have no demonstrated redundant wake or submission to remove.

## Top self symbols from the former Other phase

The phase definition is identical to P2-0. Each row counts the leaf’s own CPU. The representative path is an observed stack from that leaf toward process entry. Long paths abbreviate intermediate callers. No inclusive path values are added. Private symbols without a name retain their image and instruction offset.

<details><summary>Typing · Other self CPU 4.520 ms/operation</summary>

| Rank among named symbols | Self symbol | Source / image | CPU ms/op | Representative call path |
| --- | --- | --- | --- | --- |
| 1 | `__workq_kernreturn` | /usr/lib/system/libsystem_kernel.dylib | 1.502 | `__workq_kernreturn` → `_pthread_wqthread` |
| 2 | `mach_msg2_trap` | /usr/lib/system/libsystem_kernel.dylib | 1.433 | `mach_msg2_trap` → `mach_msg2_internal` → `mach_msg_overwrite` → `mach_msg` → `0x81aa7` → `0x802ef` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 3 | `_platform_memmove` | /usr/lib/system/libsystem_platform.dylib | 0.044 | `_platform_memmove` → `copy_nonoverlapping<u8>` → `append_elements<u8, alloc::alloc::Global>` → `spec_extend<u8, alloc::alloc::Global>` → `extend_from_slice<u8, alloc::alloc::Global>` → `push_str` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 4 | `__sendto` | /usr/lib/system/libsystem_kernel.dylib | 0.044 | `__sendto` → `g5_native_post` → `{closure#1}` → `is_some_and<unsafe extern "C" fn(u32, u64, f64, f64) -> i32, rustui_lab::g0::native_input::post::{closure_env#1}>` → `post` → `step` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 5 | `__kdebug_trace64` | /usr/lib/system/libsystem_kernel.dylib | 0.031 | `__kdebug_trace64` → `0x20bc53` → `0x27db` → `0x236f` → `0x23ad03` → `0x547333` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 6 | `kevent_id` | /usr/lib/system/libsystem_kernel.dylib | 0.013 | `kevent_id` → `0x24b83` → `0x23fa7` → `0x20c947` → `0x27db` → `0x236f` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 7 | `_kernelrpc_mach_port_deallocate_trap` | /usr/lib/system/libsystem_kernel.dylib | 0.013 | `_kernelrpc_mach_port_deallocate_trap` → `mach_port_deallocate` → `0x2769f` → `0x2800f` → `0x2f4b` → `0x27f97` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 8 | `mk_timer_arm` | /usr/lib/system/libsystem_kernel.dylib | 0.013 | `mk_timer_arm` → `0x45f43` → `0x9bc73` → `0x9ba4b` → `0x4c23` → `0x62df` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 9 | `_platform_memcmp` | /usr/lib/system/libsystem_platform.dylib | 0.010 | `_platform_memcmp` → `equal_same_length<u8, u8>` → `eq<u8, u8>` → `ne<[u8], [u8]>` → `ne<[u8], [u8]>` → `<ropey::rope::Rope as core::cmp::PartialEq>::eq` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 10 | `start_wqthread` | /usr/lib/system/libsystem_pthread.dylib | 0.010 | `start_wqthread` |
| 11 | `___chkstk_darwin` | /usr/lib/system/libsystem_pthread.dylib | 0.009 | `___chkstk_darwin` → `0x220a7` → `0x20827b` → `0x27db` → `0x236f` → `0x23ad03` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 12 | `mach_absolute_time` | /usr/lib/system/libsystem_kernel.dylib | 0.008 | `mach_absolute_time` → `mach_vm_reclaim_try_cancel` → `0x15e5b` → `0x1543f` → `0x13fd3` → `0x13963` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 13 | `os_unfair_lock_lock` | /usr/lib/system/libsystem_platform.dylib | 0.007 | `os_unfair_lock_lock` → `0x26ea7` → `0x2082cf` → `0x27db` → `0x236f` → `0x23ad03` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 14 | `kevent_qos` | /usr/lib/system/libsystem_kernel.dylib | 0.007 | `kevent_qos` → `0x24b4b` → `0x246ab` → `0x23ef3` → `0xf3db` → `exec_after_f` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 15 | `_kernelrpc_mach_port_insert_member_trap` | /usr/lib/system/libsystem_kernel.dylib | 0.006 | `_kernelrpc_mach_port_insert_member_trap` → `mach_port_insert_member` → `0x80223` → `0x15aceb` → `0xbb5df` → `0xbe96b` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |

Unresolved instruction offsets within the raw top 15 are shown with their actual ranks.

| Raw rank | Offset | Image | CPU ms/op | Representative leaf and callers |
| --- | --- | --- | --- | --- |
| 5 | `0x1ec38` | /System/Library/Frameworks/IOKit.framework/Versions/A/IOKit | 0.040 | `0x1ec38` → `0x1e007` → `0x5ff3` → `0x5e4f` → `0x1f7c7` → `0x1b59f` → `0x61b3` |
| 7 | `0x844` | /usr/lib/objc/libobjcMsgSend1.dylib | 0.020 | `0x844` → `0x1db47f` → `__invoke<*mut objc2::runtime::AnyObject, objc2::runtime::bool::Bool>` → `send<(*mut objc2::runtime::AnyObject), objc2::runtime::bool::Bool>` → `send_message<*mut objc2::runtime::AnyObject, (*mut objc2::runtime::AnyObject), objc2::runtime::bool::Bool>` → `send_message<*mut objc2::runtime::AnyObject, objc2::runtime::bool::Bool, objc2::__macro_helpers::method_family::MethodFamily<6>, (*mut objc2::runtime::AnyObject)>` → `gpui_macos::window::handle_key_event` |
| 8 | `0x844` | /usr/lib/objc/libobjcMsgSend.dylib | 0.014 | `0x844` → `0x3a7af` → `0xd063b` → `0xd029f` → `0xb7e77` → `0x26dd8b` → `0x26e13b` |
| 10 | `0x33b6c` | /usr/lib/system/libsystem_malloc.dylib | 0.013 | `0x33b6c` → `0x6f417` → `0x4ed3` → `0x33b2ff` → `0x44620b` → `0x4462e3` → `0xa710bf` |
| 13 | `0x850` | /usr/lib/objc/libobjcMsgSend1.dylib | 0.012 | `0x850` → `0xc14b1b` → `0x1dc917` → `0x1dc667` → `0x1dbcf7` → `0x1db59b` → `0x1db4d7` |

</details>

<details><summary>Caret blink · Other self CPU 2.113 ms/operation</summary>

| Rank among named symbols | Self symbol | Source / image | CPU ms/op | Representative call path |
| --- | --- | --- | --- | --- |
| 1 | `__workq_kernreturn` | /usr/lib/system/libsystem_kernel.dylib | 1.115 | `__workq_kernreturn` → `_pthread_wqthread` |
| 2 | `mach_msg2_trap` | /usr/lib/system/libsystem_kernel.dylib | 0.837 | `mach_msg2_trap` → `mach_msg2_internal` → `mach_msg_overwrite` → `mach_msg` → `0x81aa7` → `0x802ef` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 3 | `pthread_mutex_unlock` | /usr/lib/system/libsystem_pthread.dylib | 0.021 | `pthread_mutex_unlock` → `0x8293b` → `0x15bcf3` → `0x80127` → `0x15aceb` → `0xbb5df` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 4 | `trailing_zeros` | rust/library/core/src/num/nonzero.rs | 0.011 | `trailing_zeros` → `nonzero_trailing_zeros` → `lowest_set_bit` → `next` → `find_inner` → `find<(gpui::app::entity_map::EntityId, ()), alloc::alloc::Global, hashbrown::map::equivalent_key::{closure_env#0}<gpui::app::entity_map::EntityId, gpui::app::entity_map::EntityId, ()>>` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 5 | `start_wqthread` | /usr/lib/system/libsystem_pthread.dylib | 0.005 | `start_wqthread` |
| 6 | `<hashbrown::map::HashMap<(gpui::window::WindowId, u64), gpui::fast::change_present::Surface, std::hash::random::RandomState>>::rustc_entry` | /rust/deps/hashbrown-0.17.1/src/rustc_entry.rs | 0.005 | `<hashbrown::map::HashMap<(gpui::window::WindowId, u64), gpui::fast::change_present::Surface, std::hash::random::RandomState>>::rustc_entry` → `entry<(gpui::window::WindowId, u64), gpui::fast::change_present::Surface, std::hash::random::RandomState, alloc::alloc::Global>` → `gpui::fast::change_present::fast_surface_build_admit` → `immediate_build_ready` → `any_build_ready` → `<gpui_macos::window::MacWindow as gpui::platform::PlatformWindow>::immediate_build_ready` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 7 | `clear<((gpui::element::GlobalElementId, core::any::TypeId), gpui::window::ElementStateBox), alloc::alloc::Global>` | /rust/deps/hashbrown-0.17.1/src/raw.rs | 0.004 | `clear<((gpui::element::GlobalElementId, core::any::TypeId), gpui::window::ElementStateBox), alloc::alloc::Global>` → `clear<(gpui::element::GlobalElementId, core::any::TypeId), gpui::window::ElementStateBox, rustc_hash::FxBuildHasher, alloc::alloc::Global>` → `clear<(gpui::element::GlobalElementId, core::any::TypeId), gpui::window::ElementStateBox, rustc_hash::FxBuildHasher, alloc::alloc::Global>` → `clear` → `<gpui::window::Window>::draw` → `gpui::fast::immediate_present::try_draw` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 8 | `core::ptr::drop_glue::<gpui::key_dispatch::DispatchNode>` | rust/library/core/src/ptr/mod.rs | 0.004 | `core::ptr::drop_glue::<gpui::key_dispatch::DispatchNode>` → `drop_glue<[gpui::key_dispatch::DispatchNode]>` → `drop_in_place<[gpui::key_dispatch::DispatchNode]>` → `clear<gpui::key_dispatch::DispatchNode, alloc::alloc::Global>` → `<gpui::key_dispatch::DispatchTree>::clear` → `clear` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 9 | `mark_changed_retained_views_dirty` | crates/rustui-gpui-fast/src/fast/retained.rs | 0.003 | `mark_changed_retained_views_dirty` → `begin_frame` → `<gpui::window::Window>::draw_roots` → `<gpui::window::Window>::draw` → `gpui::fast::immediate_present::try_draw` → `{closure#1}` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 10 | `pthread_mutex_lock` | /usr/lib/system/libsystem_pthread.dylib | 0.003 | `pthread_mutex_lock` → `<std::sys::pal::unix::sync::mutex::Mutex>::lock` → `lock` → `lock<gpui::fast::frame_recorder::Queue>` → `record` → `gpui::window::f0_frame_record` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 11 | `drop_glue<[gpui::scene::PaintOperation]>` | rust/library/core/src/ptr/mod.rs | 0.003 | `drop_glue<[gpui::scene::PaintOperation]>` → `drop_in_place<[gpui::scene::PaintOperation]>` → `clear<gpui::scene::PaintOperation, alloc::alloc::Global>` → `<gpui::scene::Scene>::clear` → `clear` → `<gpui::window::Window>::draw` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 12 | `core::ptr::drop_glue::<alloc::boxed::Box<dyn for<'a, 'b> core::ops::function::FnMut<(usize, &'a mut gpui::window::Window, &'b mut gpui::app::App), Output = gpui::element::AnyElement>>>` | rust/library/core/src/ptr/mod.rs | 0.003 | `core::ptr::drop_glue::<alloc::boxed::Box<dyn for<'a, 'b> core::ops::function::FnMut<(usize, &'a mut gpui::window::Window, &'b mut gpui::app::App), Output = gpui::element::AnyElement>>>` → `drop_glue<dyn core::ops::function::Fn<(gpui::geometry::Bounds<gpui::geometry::Pixels>, &mut gpui::window::Window, &mut gpui::app::App), Output=bool>>` → `drop_in_place<dyn core::ops::function::Fn<(gpui::geometry::Bounds<gpui::geometry::Pixels>, &mut gpui::window::Window, &mut gpui::app::App), Output=bool>>` → `<alloc::rc::Rc<dyn for<'a, 'b> core::ops::function::Fn<(gpui::geometry::Bounds<gpui::geometry::Pixels>, &'a mut gpui::window::Window, &'b mut gpui::app::App), Output = bool>>>::drop_slow` → `drop<dyn core::ops::function::Fn<(&dyn core::any::Any, gpui::window::DispatchPhase, &mut gpui::window::Window, &mut gpui::app::App), Output=()>, alloc::alloc::Global>` → `drop_glue<alloc::rc::Rc<dyn core::ops::function::Fn<(&dyn core::any::Any, gpui::window::DispatchPhase, &mut gpui::window::Window, &mut gpui::app::App), Output=()>, alloc::alloc::Global>>` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 13 | `core::ptr::drop_glue::<std::collections::hash::set::HashSet<gpui::fast::layers::invalidate::AnimationRequest, rustc_hash::FxBuildHasher>>` | rust/library/core/src/ptr/mod.rs | 0.003 | `core::ptr::drop_glue::<std::collections::hash::set::HashSet<gpui::fast::layers::invalidate::AnimationRequest, rustc_hash::FxBuildHasher>>` → `finish_frame<gpui::fast::layers::finish_frame::{closure_env#1}>` → `finish_frame` → `finish_retained_frame` → `<gpui::window::Window>::draw` → `gpui::fast::immediate_present::try_draw` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 14 | `__kdebug_trace64` | /usr/lib/system/libsystem_kernel.dylib | 0.003 | `__kdebug_trace64` → `0x2e4f67` → `0x337cf3` → `0x1b59f` → `0x9fbf` → `0xaabb` → `0x14f57` → `0x1485b` → `_pthread_wqthread` |
| 15 | `kevent_id` | /usr/lib/system/libsystem_kernel.dylib | 0.002 | `kevent_id` → `0x24b83` → `0x23fa7` → `0x264d7` → `0x26a8b` → `0x2e498b` → `…` → `0x9e23` → `0xaabb` → `0x14f57` → `0x1485b` → `_pthread_wqthread` |

Unresolved instruction offsets within the raw top 15 are shown with their actual ranks.

| Raw rank | Offset | Image | CPU ms/op | Representative leaf and callers |
| --- | --- | --- | --- | --- |
| 4 | `0x1ec38` | /System/Library/Frameworks/IOKit.framework/Versions/A/IOKit | 0.020 | `0x1ec38` → `0x1e007` → `0x5ff3` → `0x5e4f` → `0x1f7c7` → `0x1b59f` → `0x61b3` |
| 6 | `0x3bfec` | /usr/lib/system/libsystem_malloc.dylib | 0.010 | `0x3bfec` → `drop_glue<dyn core::ops::function::Fn<(gpui::geometry::Bounds<gpui::geometry::Pixels>, &mut gpui::window::Window, &mut gpui::app::App), Output=bool>>` → `drop_in_place<dyn core::ops::function::Fn<(gpui::geometry::Bounds<gpui::geometry::Pixels>, &mut gpui::window::Window, &mut gpui::app::App), Output=bool>>` → `<alloc::rc::Rc<dyn for<'a, 'b> core::ops::function::Fn<(gpui::geometry::Bounds<gpui::geometry::Pixels>, &'a mut gpui::window::Window, &'b mut gpui::app::App), Output = bool>>>::drop_slow` → `drop<dyn core::ops::function::Fn<(&dyn core::any::Any, gpui::window::DispatchPhase, &mut gpui::window::Window, &mut gpui::app::App), Output=()>, alloc::alloc::Global>` → `drop_glue<alloc::rc::Rc<dyn core::ops::function::Fn<(&dyn core::any::Any, gpui::window::DispatchPhase, &mut gpui::window::Window, &mut gpui::app::App), Output=()>, alloc::alloc::Global>>` → `drop_glue<gpui::key_dispatch::DispatchActionListener>` |
| 12 | `0xa3b24` | /System/Library/Frameworks/AppKit.framework/Versions/C/AppKit | 0.003 | `0xa3b24` → `__invoke<*mut objc2::runtime::AnyObject>` → `send<(), *mut objc2::runtime::AnyObject>` → `send_message<*mut objc2::runtime::AnyObject, (), *mut objc2::runtime::AnyObject>` → `send_message<*mut objc2::runtime::AnyObject, *mut objc2::runtime::AnyObject, objc2::__macro_helpers::method_family::MethodFamily<6>, ()>` → `set_active_window_cursor_style` → `<gpui_macos::platform::MacPlatform as gpui::platform::Platform>::set_cursor_style` |
| 13 | `0x816e0` | /System/Library/Frameworks/CoreFoundation.framework/Versions/A/CoreFoundation | 0.003 | `0x816e0` → `0x456fb` → `0x4552f` → `0x4546f` → `0x81597` → `0x8019b` → `0x15aceb` |
| 14 | `0x12b0` | /usr/lib/system/libsystem_blocks.dylib | 0.003 | `0x12b0` → `0x1c283` → `0x1532b` → `0x26df7` → `0x1fe6b` → `0x100ab` → `0x101bb` |

</details>

<details><summary>Drag · Other self CPU 1.702 ms/operation</summary>

| Rank among named symbols | Self symbol | Source / image | CPU ms/op | Representative call path |
| --- | --- | --- | --- | --- |
| 1 | `__workq_kernreturn` | /usr/lib/system/libsystem_kernel.dylib | 0.751 | `__workq_kernreturn` → `_pthread_wqthread` |
| 2 | `mach_msg2_trap` | /usr/lib/system/libsystem_kernel.dylib | 0.592 | `mach_msg2_trap` → `mach_msg2_internal` → `mach_msg_overwrite` → `mach_msg` → `0x81aa7` → `0x802ef` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 3 | `__kdebug_trace64` | /usr/lib/system/libsystem_kernel.dylib | 0.012 | `__kdebug_trace64` → `0x20a9db` → `0x27db` → `0x236f` → `0x23ad03` → `0x547333` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 4 | `kevent_id` | /usr/lib/system/libsystem_kernel.dylib | 0.008 | `kevent_id` → `0x24b83` → `0x23fa7` → `0x20c947` → `0x27db` → `0x236f` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 5 | `start_wqthread` | /usr/lib/system/libsystem_pthread.dylib | 0.007 | `start_wqthread` |
| 6 | `kevent_qos` | /usr/lib/system/libsystem_kernel.dylib | 0.006 | `kevent_qos` → `0x24b4b` → `0x246ab` → `0x23ef3` → `0xf3db` → `exec_after_f` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 7 | `_kernelrpc_mach_port_insert_member_trap` | /usr/lib/system/libsystem_kernel.dylib | 0.004 | `_kernelrpc_mach_port_insert_member_trap` → `mach_port_insert_member` → `0x80223` → `0x15aceb` → `0xbb5df` → `0xbe96b` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 8 | `_platform_memmove` | /usr/lib/system/libsystem_platform.dylib | 0.003 | `_platform_memmove` → `0x44681f` → `0xa71077` → `0xa7216b` → `g5_native_post` → `{closure#1}` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 9 | `__bsdthread_ctl` | /usr/lib/system/libsystem_kernel.dylib | 0.003 | `__bsdthread_ctl` → `_pthread_qos_override_end_direct` → `0x39af7` → `0x10b0b` → `0x10a4b` → `0xbe987` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 10 | `mach_absolute_time` | /usr/lib/system/libsystem_kernel.dylib | 0.002 | `mach_absolute_time` → `0x11ab` → `0xf0ff` → `<std::sys::pal::unix::time::Timespec>::now` → `<std::sys::time::unix::Instant>::now` → `<std::time::Instant>::now` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 11 | `_kernelrpc_mach_port_mod_refs_trap` | /usr/lib/system/libsystem_kernel.dylib | 0.002 | `_kernelrpc_mach_port_mod_refs_trap` → `mach_port_mod_refs` → `0x340b` → `0x3ea53` → `0x2e26f7` → `0x20c83` → `…` → `0x9fbf` → `0xaabb` → `0x14f57` → `0x1485b` → `_pthread_wqthread` |
| 12 | `pthread_mutex_lock` | /usr/lib/system/libsystem_pthread.dylib | 0.001 | `pthread_mutex_lock` → `<std::sys::pal::unix::sync::mutex::Mutex>::lock` → `lock` → `lock<std::collections::hash::map::HashMap<(gpui::window::WindowId, u64), alloc::sync::Arc<std::sync::poison::mutex::Mutex<gpui::fast::present_order::PresentOrder>, alloc::alloc::Global>, std::hash::random::RandomState, alloc::alloc::Global>>` → `gpui::fast::present_order::order` → `gpui::fast::present_order::fast_order_drained` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 13 | `_kernelrpc_mach_port_extract_member_trap` | /usr/lib/system/libsystem_kernel.dylib | 0.001 | `_kernelrpc_mach_port_extract_member_trap` → `mach_port_extract_member` → `0x804df` → `0x15aceb` → `0xbb5df` → `0xbe96b` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 14 | `_platform_strlen` | /usr/lib/system/libsystem_platform.dylib | 0.001 | `_platform_strlen` → `0x15b7` → `0xa70f97` → `0xa7216b` → `g5_native_post` → `{closure#1}` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 15 | `invocation function for block in dyld4::APIs::_dyld_is_memory_immutable(void const*, unsigned long)` | /usr/lib/dyld | 0.001 | `invocation function for block in dyld4::APIs::_dyld_is_memory_immutable(void const*, unsigned long)` → `DyldSharedCache::forEachRegion(void (void const*, unsigned long long, unsigned long long, unsigned int, unsigned int, unsigned long long, unsigned long long, bool&) block_pointer) const` → `invocation function for block in dyld4::APIs::_dyld_is_memory_immutable(void const*, unsigned long)` → `DyldSharedCache::forEachCache(void (DyldSharedCache const*, bool&) block_pointer) const` → `dyld4::APIs::_dyld_is_memory_immutable(void const*, unsigned long)` → `0x12f3f` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |

Unresolved instruction offsets within the raw top 15 are shown with their actual ranks.

| Raw rank | Offset | Image | CPU ms/op | Representative leaf and callers |
| --- | --- | --- | --- | --- |
| 3 | `0x1ec38` | /System/Library/Frameworks/IOKit.framework/Versions/A/IOKit | 0.019 | `0x1ec38` → `0x1e007` → `0x5ff3` → `0x5e4f` → `0x1f7c7` → `0x1b59f` → `0x61b3` |
| 8 | `0x844` | /usr/lib/objc/libobjcMsgSend1.dylib | 0.004 | `0x844` → `0x3891cb` → `0x38988b` → `0x38b42b` → `0x15fb97` → `__invoke<*mut objc2::runtime::AnyObject, ()>` → `send_super<(*mut objc2::runtime::AnyObject), ()>` |
| 13 | `0x850` | /usr/lib/objc/libobjcMsgSend1.dylib | 0.002 | `0x850` → `0x15fb77` → `__invoke<*mut objc2::runtime::AnyObject, ()>` → `send_super<(*mut objc2::runtime::AnyObject), ()>` → `send_super_message<*mut objc2::runtime::AnyObject, (*mut objc2::runtime::AnyObject), ()>` → `send_super_message<&objc2::runtime::AnyObject, (), objc2::__macro_helpers::method_family::MethodFamily<6>, (*mut objc2::runtime::AnyObject)>` → `gpui_macos::fast::composition::send_window_event` |
| 15 | `0x33b6c` | /usr/lib/system/libsystem_malloc.dylib | 0.002 | `0x33b6c` → `0x31ef` → `0x394c8f` → `0x547287` → `0x162f` → `0x80c7f` → `0x80b77` |

</details>

<details><summary>Bare GPUI · Other self CPU 2.239 ms/operation</summary>

| Rank among named symbols | Self symbol | Source / image | CPU ms/op | Representative call path |
| --- | --- | --- | --- | --- |
| 1 | `__workq_kernreturn` | /usr/lib/system/libsystem_kernel.dylib | 1.343 | `__workq_kernreturn` → `_pthread_wqthread` |
| 2 | `mach_msg2_trap` | /usr/lib/system/libsystem_kernel.dylib | 0.822 | `mach_msg2_trap` → `mach_msg2_internal` → `mach_msg_overwrite` → `mach_msg` → `0x81aa7` → `0x802ef` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 3 | `start_wqthread` | /usr/lib/system/libsystem_pthread.dylib | 0.012 | `start_wqthread` |
| 4 | `kevent_id` | /usr/lib/system/libsystem_kernel.dylib | 0.004 | `kevent_id` → `0x24b83` → `0x23fa7` → `0x264d7` → `0x269b7` → `0x1d9eb` → `…` → `0x9fbf` → `0xaabb` → `0x14f57` → `0x1485b` → `_pthread_wqthread` |
| 5 | `pthread_mutex_lock` | /usr/lib/system/libsystem_pthread.dylib | 0.003 | `pthread_mutex_lock` → `<std::sys::pal::unix::sync::mutex::Mutex>::lock` → `lock` → `lock<gpui::fast::present_order::PresentOrder>` → `gpui::fast::present_order::fast_order_drained` → `drained` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 6 | `wake` | crates/rustui-gpui-fast/src/fast/native_scheduler.rs | 0.002 | `wake` → `{closure#0}` → `is_some_and<&mut gpui::fast::immediate_present::Entry, gpui::fast::immediate_present::try_draw::{closure#1}::{closure_env#0}>` → `{closure#1}` → `try_with<core::cell::RefCell<std::collections::hash::map::HashMap<gpui::window::WindowId, gpui::fast::immediate_present::Entry, std::hash::random::RandomState, alloc::alloc::Global>>, gpui::fast::immediate_present::try_draw::{closure_env#1}, bool>` → `with<core::cell::RefCell<std::collections::hash::map::HashMap<gpui::window::WindowId, gpui::fast::immediate_present::Entry, std::hash::random::RandomState, alloc::alloc::Global>>, gpui::fast::immediate_present::try_draw::{closure_env#1}, bool>` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 7 | `mach_timebase_info` | /usr/lib/system/libsystem_kernel.dylib | 0.002 | `mach_timebase_info` → `0x111b` → `0xf0ff` → `<std::sys::pal::unix::time::Timespec>::now` → `<std::sys::time::unix::Instant>::now` → `<std::time::Instant>::now` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 8 | `__proc_info` | /usr/lib/system/libsystem_kernel.dylib | 0.002 | `__proc_info` → `0x278f3` → `0x1b59f` → `0x61b3` → `0x192a7` → `0x17f7b` → `0x9e23` → `0xaabb` → `0x14f57` → `0x1485b` → `_pthread_wqthread` |
| 9 | `restore_accessed` | rust/library/std/src/sys/alloc/unix.rs | 0.002 | `restore_accessed` → `record_entities_accessed` → `<gpui::window::Window>::draw` → `gpui::fast::immediate_present::try_draw` → `{closure#1}` → `<gpui::app::App>::update_window_id::<(), gpui::fast::immediate_present::install::{closure#2}::{closure#0}::{closure#1}>::{closure#0}` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 10 | `read` | /usr/lib/system/libsystem_kernel.dylib | 0.001 | `read` → `<std::sys::fd::unix::FileDesc>::read` → `<&std::sys::fd::unix::FileDesc as std::io::Read>::read` → `std::io::default_read_to_end::small_probe_read::<&std::sys::fd::unix::FileDesc>` → `std::io::default_read_to_end::<&std::sys::fd::unix::FileDesc>` → `<&std::sys::fd::unix::FileDesc as std::io::Read>::read_to_end` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 11 | `__bsdthread_ctl` | /usr/lib/system/libsystem_kernel.dylib | 0.001 | `__bsdthread_ctl` → `_pthread_qos_override_end_direct` → `0x39af7` → `0x10b0b` → `0x10a4b` → `0xbe987` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 12 | `{closure#0}` | crates/rustui-gpui-fast/src/fast/latency_breakdown.rs | 0.001 | `{closure#0}` → `record<gpui::fast::latency_breakdown::draw::{closure_env#0}>` → `draw` → `<gpui::window::Window>::draw` → `gpui::fast::immediate_present::try_draw` → `{closure#1}` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 13 | `<gpui::taffy::TaffyLayoutEngine>::stretch_auto_size_to_fill` | crates/rustui-gpui-fast/src/taffy.rs | 0.001 | `<gpui::taffy::TaffyLayoutEngine>::stretch_auto_size_to_fill` → `<gpui::window::Window>::draw_roots` → `<gpui::window::Window>::draw` → `gpui::fast::immediate_present::try_draw` → `{closure#1}` → `<gpui::app::App>::update_window_id::<(), gpui::fast::immediate_present::install::{closure#2}::{closure#0}::{closure#1}>::{closure#0}` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 14 | `iter<(gpui::element::GlobalElementId, gpui::fast::layers::invalidate::PaintedContainer)>` | /rust/deps/hashbrown-0.17.1/src/raw.rs | 0.001 | `iter<(gpui::element::GlobalElementId, gpui::fast::layers::invalidate::PaintedContainer)>` → `iter<(gpui::element::GlobalElementId, gpui::fast::layers::invalidate::PaintedContainer), alloc::alloc::Global>` → `retain<gpui::element::GlobalElementId, gpui::fast::layers::invalidate::PaintedContainer, rustc_hash::FxBuildHasher, alloc::alloc::Global, gpui::fast::layers::invalidate::{impl#2}::finish_frame::{closure_env#0}<gpui::fast::layers::finish_frame::{closure_env#1}>>` → `retain<gpui::element::GlobalElementId, gpui::fast::layers::invalidate::PaintedContainer, rustc_hash::FxBuildHasher, alloc::alloc::Global, gpui::fast::layers::invalidate::{impl#2}::finish_frame::{closure_env#0}<gpui::fast::layers::finish_frame::{closure_env#1}>>` → `finish_frame<gpui::fast::layers::finish_frame::{closure_env#1}>` → `finish_frame` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 15 | `__kdebug_trace64` | /usr/lib/system/libsystem_kernel.dylib | 0.001 | `__kdebug_trace64` → `0x15bef7` → `0x80127` → `0x15aceb` → `0xbb5df` → `0xbe96b` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |

Unresolved instruction offsets within the raw top 15 are shown with their actual ranks.

| Raw rank | Offset | Image | CPU ms/op | Representative leaf and callers |
| --- | --- | --- | --- | --- |
| 4 | `0x1ec38` | /System/Library/Frameworks/IOKit.framework/Versions/A/IOKit | 0.010 | `0x1ec38` → `0x1e007` → `0x5ff3` → `0x5e4f` → `0x1f7c7` → `0x1b59f` → `0x61b3` |
| 5 | `0x1061c` | /usr/lib/libobjc.A.dylib | 0.005 | `0x1061c` → `0x10513` → `instance_variable` → `get_window_state` → `set_active_window_cursor_style` → `<gpui_macos::platform::MacPlatform as gpui::platform::Platform>::set_cursor_style` → `reset_cursor_style` |
| 8 | `0x7f4c` | /System/Library/Frameworks/CoreFoundation.framework/Versions/A/CoreFoundation | 0.002 | `0x7f4c` → `0x4dcaf` → `0x2e407f` → `0x1dbf57` → `0x1ffb3` → `0x1fec3` → `0x100ab` |
| 12 | `0x808` | /usr/lib/objc/libobjcMsgSend2.dylib | 0.002 | `0x808` → `0x27847` → `0x1b59f` → `0x61b3` → `0x192a7` → `0x17f7b` → `0x9e23` |
| 15 | `0xdac4` | /usr/lib/libobjc.A.dylib | 0.001 | `0xdac4` → `0xd9cb` → `0x2e7883` → `0x2e4f13` → `0x337cf3` → `0x1b59f` → `0x9fbf` |

</details>

<details><summary>Empty RustUI host · Other self CPU 1.664 ms/operation</summary>

| Rank among named symbols | Self symbol | Source / image | CPU ms/op | Representative call path |
| --- | --- | --- | --- | --- |
| 1 | `__workq_kernreturn` | /usr/lib/system/libsystem_kernel.dylib | 1.144 | `__workq_kernreturn` → `_pthread_wqthread` |
| 2 | `mach_msg2_trap` | /usr/lib/system/libsystem_kernel.dylib | 0.414 | `mach_msg2_trap` → `mach_msg2_internal` → `mach_msg_overwrite` → `mach_msg` → `0x81aa7` → `0x802ef` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 3 | `kevent_id` | /usr/lib/system/libsystem_kernel.dylib | 0.008 | `kevent_id` → `0x24b83` → `0x23fa7` → `0x264d7` → `0x268bf` → `0x2e30b3` → `…` → `0x9e23` → `0xaabb` → `0x14f57` → `0x1485b` → `_pthread_wqthread` |
| 4 | `start_wqthread` | /usr/lib/system/libsystem_pthread.dylib | 0.006 | `start_wqthread` |
| 5 | `eq<gpui::window::WindowId, u64>` | rust/library/core/src/tuple.rs | 0.004 | `eq<gpui::window::WindowId, u64>` → `{closure#0}<(gpui::window::WindowId, u64), gpui::fast::change_present::Surface, std::hash::random::RandomState, alloc::alloc::Global>` → `{closure#0}<((gpui::window::WindowId, u64), gpui::fast::change_present::Surface), alloc::alloc::Global, hashbrown::rustc_entry::{impl#0}::rustc_entry::{closure_env#0}<(gpui::window::WindowId, u64), gpui::fast::change_present::Surface, std::hash::random::RandomState, alloc::alloc::Global>>` → `find_inner` → `find<((gpui::window::WindowId, u64), gpui::fast::change_present::Surface), alloc::alloc::Global, hashbrown::rustc_entry::{impl#0}::rustc_entry::{closure_env#0}<(gpui::window::WindowId, u64), gpui::fast::change_present::Surface, std::hash::random::RandomState, alloc::alloc::Global>>` → `<hashbrown::map::HashMap<(gpui::window::WindowId, u64), gpui::fast::change_present::Surface, std::hash::random::RandomState>>::rustc_entry` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 6 | `gpui::fast::immediate_present::try_draw` | crates/rustui-gpui-fast/src/fast/immediate_present.rs | 0.003 | `gpui::fast::immediate_present::try_draw` → `{closure#1}` → `<gpui::app::App>::update_window_id::<(), gpui::fast::immediate_present::install::{closure#2}::{closure#0}::{closure#1}>::{closure#0}` → `{closure#0}` → `update<(), gpui::app::{impl#14}::update_window_erased::{closure_env#0}>` → `<gpui::app::App>::update_window_erased` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 7 | `gpui::window::with_element_arena::<gpui::arena::ArenaBox<gpui::element::Drawable<gpui::view::ViewElement<gpui::view::AnyView>>>, <gpui::element::AnyElement>::new<gpui::view::ViewElement<gpui::view::AnyView>>::{closure#0}>::{closure#0}` | crates/rustui-gpui-fast/src/window.rs | 0.003 | `gpui::window::with_element_arena::<gpui::arena::ArenaBox<gpui::element::Drawable<gpui::view::ViewElement<gpui::view::AnyView>>>, <gpui::element::AnyElement>::new<gpui::view::ViewElement<gpui::view::AnyView>>::{closure#0}>::{closure#0}` → `gpui::window::with_element_arena_erased` → `with_element_arena<gpui::arena::ArenaBox<gpui::element::Drawable<gpui::view::ViewElement<gpui::view::AnyView>>>, gpui::element::{impl#11}::new::{closure_env#0}<gpui::view::ViewElement<gpui::view::AnyView>>>` → `new<gpui::view::ViewElement<gpui::view::AnyView>>` → `into_any<gpui::view::ViewElement<gpui::view::AnyView>>` → `<gpui::view::AnyView as gpui::element::IntoElement>::into_any_element` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 8 | `allocate` | crates/rustui-gpui-fast/src/arena.rs | 0.002 | `allocate` → `alloc<gpui::element::Drawable<gpui::view::ViewElement<gpui::view::AnyView>>, gpui::element::{impl#11}::new::{closure#0}::{closure_env#0}<gpui::view::ViewElement<gpui::view::AnyView>>>` → `{closure#0}<gpui::view::ViewElement<gpui::view::AnyView>>` → `gpui::window::with_element_arena::<gpui::arena::ArenaBox<gpui::element::Drawable<gpui::view::ViewElement<gpui::view::AnyView>>>, <gpui::element::AnyElement>::new<gpui::view::ViewElement<gpui::view::AnyView>>::{closure#0}>::{closure#0}` → `gpui::window::with_element_arena_erased` → `with_element_arena<gpui::arena::ArenaBox<gpui::element::Drawable<gpui::view::ViewElement<gpui::view::AnyView>>>, gpui::element::{impl#11}::new::{closure_env#0}<gpui::view::ViewElement<gpui::view::AnyView>>>` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 9 | `<gpui::scene::Scene>::clear` | crates/rustui-gpui-fast/src/scene.rs | 0.002 | `<gpui::scene::Scene>::clear` → `clear` → `<gpui::window::Window>::draw` → `gpui::fast::immediate_present::try_draw` → `{closure#1}` → `<gpui::app::App>::update_window_id::<(), gpui::fast::immediate_present::install::{closure#2}::{closure#0}::{closure#1}>::{closure#0}` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 10 | `<gpui::window::Window>::draw_roots` | crates/rustui-gpui-fast/src/window.rs | 0.002 | `<gpui::window::Window>::draw_roots` → `<gpui::window::Window>::draw` → `gpui::fast::immediate_present::try_draw` → `{closure#1}` → `<gpui::app::App>::update_window_id::<(), gpui::fast::immediate_present::install::{closure#2}::{closure#0}::{closure#1}>::{closure#0}` → `{closure#0}` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 11 | `read` | /usr/lib/system/libsystem_kernel.dylib | 0.002 | `read` → `<std::sys::fd::unix::FileDesc>::read` → `<&std::sys::fd::unix::FileDesc as std::io::Read>::read` → `std::io::default_read_to_end::small_probe_read::<&std::sys::fd::unix::FileDesc>` → `std::io::default_read_to_end::<&std::sys::fd::unix::FileDesc>` → `<&std::sys::fd::unix::FileDesc as std::io::Read>::read_to_end` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 12 | `_kernelrpc_mach_port_mod_refs_trap` | /usr/lib/system/libsystem_kernel.dylib | 0.002 | `_kernelrpc_mach_port_mod_refs_trap` → `mach_port_mod_refs` → `0x340b` → `0x3ea53` → `0x2e26f7` → `0x20c83` → `…` → `0x9fbf` → `0xaabb` → `0x14f57` → `0x1485b` → `_pthread_wqthread` |
| 13 | `<hashbrown::map::HashMap<gpui::window::WindowId, gpui::fast::latency_breakdown::Win, std::hash::random::RandomState>>::rustc_entry` | /rust/deps/hashbrown-0.17.1/src/rustc_entry.rs | 0.002 | `<hashbrown::map::HashMap<gpui::window::WindowId, gpui::fast::latency_breakdown::Win, std::hash::random::RandomState>>::rustc_entry` → `entry<gpui::window::WindowId, gpui::fast::latency_breakdown::Win, std::hash::random::RandomState, alloc::alloc::Global>` → `{closure#0}` → `record<gpui::fast::latency_breakdown::draw::{closure_env#0}>` → `draw` → `<gpui::window::Window>::draw` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 14 | `compare_exchange_weak` | rust/library/core/src/sync/atomic.rs | 0.001 | `compare_exchange_weak` → `try_lock_weak<gpui::profiler::ThreadTimings, spin::relax::Spin>` → `lock<gpui::profiler::ThreadTimings, spin::relax::Spin>` → `lock<gpui::profiler::ThreadTimings, spin::relax::Spin>` → `{closure#0}` → `try_with<core::cell::lazy::LazyCell<alloc::sync::Arc<spin::mutex::Mutex<gpui::profiler::ThreadTimings, spin::relax::Spin>, alloc::alloc::Global>, fn() -> alloc::sync::Arc<spin::mutex::Mutex<gpui::profiler::ThreadTimings, spin::relax::Spin>, alloc::alloc::Global>>, gpui::profiler::update_running_task::{closure_env#0}, ()>` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |
| 15 | `kevent_qos` | /usr/lib/system/libsystem_kernel.dylib | 0.001 | `kevent_qos` → `0x24b4b` → `0x246ab` → `0x23ef3` → `0xf3db` → `exec_after_f` → `…` → `std::panicking::catch_unwind::<isize, std::rt::lang_start_internal::{closure#0}>` → `std::panic::catch_unwind::<std::rt::lang_start_internal::{closure#0}, isize>` → `std::rt::lang_start_internal` → `main` → `start` |

Unresolved instruction offsets within the raw top 15 are shown with their actual ranks.

| Raw rank | Offset | Image | CPU ms/op | Representative leaf and callers |
| --- | --- | --- | --- | --- |
| 3 | `0x1ec38` | /System/Library/Frameworks/IOKit.framework/Versions/A/IOKit | 0.026 | `0x1ec38` → `0x1e007` → `0x5ff3` → `0x5e4f` → `0x1f7c7` → `0x1b59f` → `0x61b3` |
| 6 | `0x9a90` | /System/Library/Frameworks/Foundation.framework/Versions/C/Foundation | 0.005 | `0x9a90` → `0x37bf7` → `0xb8757` → `0x13fb` → `0x11bf` → `0x1ffbb` → `0x1fec3` |
| 9 | `0x37b74` | /System/Library/Frameworks/CoreFoundation.framework/Versions/A/CoreFoundation | 0.003 | `0x37b74` → `0xb8757` → `0x13fb` → `0x11bf` → `0x1ffbb` → `0x1fec3` → `0x100ab` |
| 13 | `0x844` | /usr/lib/objc/libobjcMsgSend.dylib | 0.002 | `0x844` → `__invoke<*mut objc2::runtime::AnyObject>` → `send<(), *mut objc2::runtime::AnyObject>` → `send_message<*mut objc2::runtime::AnyObject, (), *mut objc2::runtime::AnyObject>` → `send_message<&objc2::runtime::AnyClass, *mut objc2::runtime::AnyObject, objc2::__macro_helpers::method_family::MethodFamily<6>, ()>` → `set_active_window_cursor_style` → `<gpui_macos::platform::MacPlatform as gpui::platform::Platform>::set_cursor_style` |

</details>

## Appendix · Individual threads

<details><summary>Typing</summary>

| TID | Recorded name | CPU ms/op | Role split, ms/op |
| --- | --- | --- | --- |
| 10406797 | plain | 4.882 | main 4.882 |
| 10406838 | Thread <10406838> | 0.749 | libdispatch/workqueue 0.405, timers 0.000, highlighter/parse 0.338, other 0.005, Metal/AGX 0.001 |
| 10406876 | Thread <10406876> | 0.674 | libdispatch/workqueue 0.348, highlighter/parse 0.323, other 0.002, Metal/AGX 0.001, timers 0.000 |
| 10406811 | Thread <10406811> | 0.630 | libdispatch/workqueue 0.349, highlighter/parse 0.280, other 0.002, Metal/AGX 0.000, timers 0.000 |
| 10406810 | Thread <10406810> | 0.513 | libdispatch/workqueue 0.289, highlighter/parse 0.223, other 0.001, timers 0.000, Metal/AGX 0.000 |
| 10406884 | Thread <10406884> | 0.360 | libdispatch/workqueue 0.180, highlighter/parse 0.178, other 0.001, Metal/AGX 0.000 |
| 10406837 | com.apple.NSEventThread | 0.306 | AppKit event thread 0.305, timers 0.001 |
| 10407107 | Thread <10407107> | 0.000 | other 0.000 |

</details>

<details><summary>Caret blink</summary>

| TID | Recorded name | CPU ms/op | Role split, ms/op |
| --- | --- | --- | --- |
| 10410383 | plain | 1.498 | main 1.498 |
| 10410417 | Thread <10410417> | 0.311 | libdispatch/workqueue 0.309, other 0.002 |
| 10410413 | Thread <10410413> | 0.256 | libdispatch/workqueue 0.254, timers 0.000, other 0.001 |
| 10410414 | Thread <10410414> | 0.195 | libdispatch/workqueue 0.194, other 0.001, timers 0.001 |
| 10410987 | Thread <10410987> | 0.166 | libdispatch/workqueue 0.165, other 0.001 |
| 10410450 | Thread <10410450> | 0.139 | libdispatch/workqueue 0.138, other 0.001 |
| 10410416 | com.apple.NSEventThread | 0.127 | AppKit event thread 0.127 |
| 10411075 | Thread <10411075> | 0.107 | libdispatch/workqueue 0.105, Metal/AGX 0.001 |

</details>

<details><summary>Drag</summary>

| TID | Recorded name | CPU ms/op | Role split, ms/op |
| --- | --- | --- | --- |
| 10419732 | plain | 1.396 | main 1.396 |
| 10419764 | Thread <10419764> | 0.161 | libdispatch/workqueue 0.159, other 0.002, Metal/AGX 0.000, timers 0.000 |
| 10419807 | Thread <10419807> | 0.160 | libdispatch/workqueue 0.159, other 0.001, timers 0.000, Metal/AGX 0.000 |
| 10419763 | Thread <10419763> | 0.150 | libdispatch/workqueue 0.148, other 0.001, Metal/AGX 0.000, timers 0.000 |
| 10419809 | Thread <10419809> | 0.135 | libdispatch/workqueue 0.134, other 0.001, timers 0.000, Metal/AGX 0.000 |
| 10419812 | Thread <10419812> | 0.105 | libdispatch/workqueue 0.104, Metal/AGX 0.000, other 0.001, timers 0.000 |
| 10420030 | Thread <10420030> | 0.090 | other 0.001, libdispatch/workqueue 0.089, timers 0.000, Metal/AGX 0.000 |
| 10420031 | Thread <10420031> | 0.000 | other 0.000 |

</details>

<details><summary>Bare GPUI</summary>

| TID | Recorded name | CPU ms/op | Role split, ms/op |
| --- | --- | --- | --- |
| 10422037 | minimal | 0.979 | main 0.979 |
| 10422135 | Thread <10422135> | 0.451 | libdispatch/workqueue 0.451, Metal/AGX 0.000, other 0.001 |
| 10422067 | Thread <10422067> | 0.363 | libdispatch/workqueue 0.357, Metal/AGX 0.001, other 0.005 |
| 10422073 | Thread <10422073> | 0.314 | libdispatch/workqueue 0.312, other 0.003 |
| 10422096 | Thread <10422096> | 0.158 | libdispatch/workqueue 0.156, other 0.002 |
| 10422068 | Thread <10422068> | 0.107 | libdispatch/workqueue 0.105, Metal/AGX 0.000, other 0.002 |
| 10422072 | com.apple.NSEventThread | 0.001 | AppKit event thread 0.001 |

</details>

<details><summary>Empty RustUI host</summary>

| TID | Recorded name | CPU ms/op | Role split, ms/op |
| --- | --- | --- | --- |
| 10424283 | minimal | 0.798 | main 0.798 |
| 10424360 | Thread <10424360> | 0.303 | libdispatch/workqueue 0.302, other 0.000 |
| 10424315 | Thread <10424315> | 0.300 | libdispatch/workqueue 0.299, timers 0.000, Metal/AGX 0.001 |
| 10424319 | Thread <10424319> | 0.242 | libdispatch/workqueue 0.240, other 0.003 |
| 10424314 | Thread <10424314> | 0.232 | libdispatch/workqueue 0.231, other 0.001 |
| 10424348 | Thread <10424348> | 0.133 | libdispatch/workqueue 0.131, other 0.002 |
| 10424318 | com.apple.NSEventThread | 0.001 | AppKit event thread 0.001 |

</details>

## Appendix · Capture conditions

Percentages use one logical core. The background measure excludes the app, harness, sampler, Codex and its agents, WindowServer and kernel_task. Start and end top fives were measured outside the timed interval. Above 10% the capture is loaded. Above 200% or under reported thermal/performance throttling it is rejected.

| Capture in time order | Label | Background start / window / end | WindowServer / kernel | User / system seconds | Top five start | Top five end |
| --- | --- | --- | --- | --- | --- | --- |
| typing · plain 1 | loaded | 20.1% / 24.7% / 23.0% | 24.4% / 9.9% | 4.558 / 0.864 | cloudd 4.6%, WidgetRenderer_Activities 3.6%, launchd 3.3%, com.apple.DriverKit-AppleBCMWLAN 1.0%, nsurlsessiond 0.8% | cloudd 4.1%, WidgetRenderer_Activities 3.4%, dasd 1.2%, com.apple.DriverKit-AppleBCMWLAN 1.2%, nsurlsessiond 0.9% |
| typing · sampled 1 | loaded | 20.8% / 55.1% / 15.4% | 25.0% / 9.9% | 4.063 / 0.797 | cloudd 4.9%, launchd 3.7%, WidgetRenderer_Activities 3.2%, com.apple.DriverKit-AppleBCMWLAN 0.8%, AXVisualSupportAgent 0.6% | WidgetRenderer_Activities 3.1%, airportd 2.3%, com.apple.DriverKit-AppleBCMWLAN 0.8%, wifianalyticsd 0.7%, ControlCenter 0.6% |
| typing · diagnostic 1 | loaded | 10.1% / 22.7% / 12.0% | 23.8% / 9.9% | 4.540 / 0.848 | WidgetRenderer_Activities 3.4%, AXVisualSupportAgent 0.7%, com.apple.DriverKit-AppleBCMWLAN 0.7%, ControlCenter 0.5%, clocksyncd 0.4% | WidgetRenderer_Activities 3.4%, com.apple.DriverKit-AppleBCMWLAN 1.0%, duetexpertd 0.6%, AXVisualSupportAgent 0.6%, clocksyncd 0.5% |
| idle · sampled 1 | loaded | 15.0% / 23.1% / 13.7% | 22.0% / 11.6% | 0.205 / 0.117 | cloudd 4.8%, WidgetRenderer_Activities 3.2%, nsurlsessiond 0.8%, com.apple.DriverKit-AppleBCMWLAN 0.8%, AXVisualSupportAgent 0.6% | WidgetRenderer_Activities 3.7%, AXVisualSupportAgent 0.8%, com.apple.DriverKit-AppleBCMWLAN 0.6%, ControlCenter 0.6%, corebrightnessd 0.5% |
| idle · diagnostic 1 | loaded | 13.1% / 22.3% / 75.0% | 21.3% / 11.6% | 0.269 / 0.175 | WidgetRenderer_Activities 3.6%, PerfPowerServices 2.0%, com.apple.DriverKit-AppleBCMWLAN 1.2%, AXVisualSupportAgent 0.7%, ControlCenter 0.6% | duetexpertd 40.5%, WidgetRenderer_Activities 4.9%, MenuBarAgent 1.8%, PerfPowerServices 1.7%, AXVisualSupportAgent 1.5% |
| idle · plain 1 | loaded | 37.1% / 27.0% / 31.5% | 21.5% / 11.5% | 0.212 / 0.125 | bird 14.5%, fileproviderd 7.9%, WidgetRenderer_Activities 3.4%, cloudd 1.4%, com.apple.DriverKit-AppleBCMWLAN 0.8% | WidgetRenderer_Activities 5.0%, launchd 2.2%, PerfPowerServices 1.8%, MenuBarAgent 1.8%, AXVisualSupportAgent 1.5% |
| drag · diagnostic 1 | loaded | 19.4% / 63.7% / 19.7% | 47.4% / 16.5% | 10.171 / 5.174 | WidgetRenderer_Activities 4.0%, dasd 0.9%, com.apple.DriverKit-AppleBCMWLAN 0.8%, runningboardd 0.8%, AXVisualSupportAgent 0.7% | WidgetRenderer_Activities 3.4%, launchd 3.4%, locationd 1.1%, airportd 1.1%, com.apple.DriverKit-AppleBCMWLAN 0.9% |
| drag · plain 1 | loaded | 16.2% / 23.1% / 25.1% | 49.0% / 14.9% | 9.892 / 5.120 | cloudd 5.1%, WidgetRenderer_Activities 3.4%, nsurlsessiond 0.8%, ControlCenter 0.7%, com.apple.DriverKit-AppleBCMWLAN 0.7% | cloudd 4.2%, WidgetRenderer_Activities 3.5%, launchd 2.5%, PerfPowerServices 1.9%, dasd 1.1% |
| drag · sampled 1 | loaded | 16.1% / 53.2% / 15.9% | 49.0% / 16.5% | 9.157 / 4.639 | cloudd 4.4%, WidgetRenderer_Activities 3.6%, com.apple.DriverKit-AppleBCMWLAN 0.9%, nsurlsessiond 0.8%, AXVisualSupportAgent 0.7% | airportd 2.0%, com.apple.DriverKit-AppleBCMWLAN 1.8%, wifianalyticsd 0.9%, AXVisualSupportAgent 0.8%, configd 0.7% |
| minimal · host 1 | loaded | 9.7% / 20.2% / 45.8% | 18.8% / 11.6% | 0.134 / 0.107 | launchd 3.0%, com.apple.DriverKit-AppleBCMWLAN 0.8%, AXVisualSupportAgent 0.7%, ControlCenter 0.5%, clocksyncd 0.5% | bird 14.0%, fileproviderd 7.7%, cloudd 5.0%, nsurlsessiond 1.4%, AXVisualSupportAgent 1.1% |
| minimal · bare 1 | loaded | 4.5% / 19.9% / 17.4% | 18.7% / 11.6% | 0.160 / 0.126 | airportd 2.1%, com.apple.DriverKit-AppleBCMWLAN 1.5%, locationd 1.1%, eligibilityd 0.8%, AXVisualSupportAgent 0.8% | cloudd 2.9%, AXVisualSupportAgent 1.1%, com.apple.DriverKit-AppleBCMWLAN 0.8%, ControlCenter 0.7%, corebrightnessd 0.7% |

Build the frozen executables and observer with scripts/perf/build_p2_cpu.sh. Pass its output and a new results directory to scripts/perf/run_p2_cpu.py. Run scripts/perf/p2_self_cpu.py with the sampled directory and matching executable, with LLVM_SYMBOLIZER pointing to llvm-symbolizer. Check SCK transitions and individual submission histograms before comparing the minimal arms.
