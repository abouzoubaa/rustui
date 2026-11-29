# P2-0 · Work per native operation

Hover repeatedly materialized the same 5,000 labels. Building and validating the source consumed 0.101 sampled CPU ms per handled move. Copying the same literal labels during resolution consumed another 0.062 ms. Six native workloads qualified under the profiling rule. These are CPU costs measured with diagnostics active.

## Capture conditions

RustUI Lab used the shipping macOS profile, display sync on and damage off. The release executable used the repository’s 1.98.0 compiler, debug line tables, buffered logging, the native Cocoa event driver and the diagnostic allocation counter. All windows measured 1200 × 800 points at 2× scale. The runner invoked this same executable and waited 60 seconds before the starting load sample for each primary capture. Normal scene warmup also preceded the timed window. The frozen executable’s SHA-256 was `e293b8fa05e7c5b3708c00bb2042c86ce54f5bbbbd3416c52084a053f6402037`.

Samply sampled at 2,000 Hz. The analysis selects the Lab PID, clips samples at both workload boundaries and weights each observed stack by the thread CPU delta. The thread split uses the live main thread’s Mach user/system CPU and the process’s own user/system clocks. The worker column includes every other thread, including the driver. No other commands ran during a capture.

The primary series below used one frozen binary for all six workloads. The earlier series established the native fixtures and exercised the counter wiring. Those series waited after first launch of each new binary; the primary series repeated the settling interval before every attempt. Appendix A includes their environmental readings so discarded or superseded attempts are visible. Before the owner approved a profiling-specific rule, the original four typing preflights measured 177.66%, 148.67%, 150.25% and 177.34% of one core; no workload was launched in those attempts. The paired comparison limit remains 10% of one core. [Measurement rules](MEASUREMENT_RULES.md)

| Workload | Measured unit and inputs | Seconds | Operations | Background start / window / end | Label |
| --- | --- | --- | --- | --- | --- |
| Typing | 10,000-line Rust editor, 10 native key events/s | 60.00 | 598 | 26.96% / 49.67% / 26.08% | loaded |
| Scroll | 5,000-row list, native wheel movement | 60.00 | 6459 | 8.07% / 29.96% / 10.56% | loaded |
| Hover | 5,000-row list, native pointer row sweep | 60.01 | 6401 | 12.07% / 20.30% / 68.50% | loaded |
| Drag | Native mouse drag on the card board | 60.01 | 6340 | 41.31% / 17.99% / 82.96% | loaded |
| Log append | 10 timer appends/s after 1,000 seed rows | 60.10 | 600 | 34.22% / 21.66% / 12.41% | loaded |
| Focused idle | Focused text field, caret only | 60.06 | 116 | 8.99% / 21.56% / 15.78% | loaded |

## Work per drawn frame

Medians below use observations containing exactly one draw. Batched observations contribute to totals but cannot identify a single frame. Allocation count and bytes cover the whole Lab process between observations, including work between draws. Scene bytes are initialized primitive payload plus path vertices. They exclude reserved capacity, layer metadata and texture memory.

| Workload | Single-draw observations / total draws | View entities rendered / directly notified | All notifying entities | Layout nodes with bounds computed / dirty at solve | Solver leaves computed | Elements prepainted | Fresh / replayed primitive insertions | Final scene bytes | Heap allocations / bytes |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Typing | 551 / 599 | 2 / 2 | 2 | 18 / 0 | 0 | 30 | 888 / 1 | 112,392 | 1,868 / 3,470,280 |
| Scroll | 6,348 / 6,384 | 1 / 1 | 1 | 8 / 0 | 0 | 5 | 674 / 1 | 73,232 | 366 / 265,768 |
| Hover | 6,136 / 6,214 | 2 / 1 | 1 | 186 / 0 | 0 | 211 | 394 / 1 | 44,336 | 11,256 / 674,570 |
| Drag | 6,233 / 6,259 | 1 / 1 | 1 | 8 / 5 | 0 | 6 | 31 / 1 | 3,776 | 196 / 35,264 |
| Log append | 576 / 576 | 1 / 1 | 1 | 69 / 2 | 1 | 65 | 1,861 / 1 | 104,480 | 979 / 1,373,191 |
| Focused idle | 116 / 116 | 2 / 1 | 2 | 8 / 0 | 0 | 9 | 23.5 / 1 | 3,248 | 410 / 54,133 |

Direct state change is observable at the framework boundary as a distinct previously rendered entity passed to App::notify since the preceding draw. This does not inspect arbitrary application data for semantic equality. The layout comparison counts distinct NodeIds with an absolute-bounds cache miss in GPUI, and distinct NodeIds whose Taffy cache was dirty before a root solve. The separate solver column counts distinct leaves actually computed. Internal flex/grid solver visits and GPUI bounds computations are different units. Primitive insertion counts include insertions during scene construction; replay insertions are counted separately. GPUI can emit an already-rasterized tile as a fresh sprite.

## CPU per operation

All values are CPU milliseconds per measured unit. The phase columns use the innermost identifiable symbol on the on-CPU stack. A dash means no samples were attributable to that phase. Residual work stays in Other. Phase sums can differ from process CPU due to sampling, short-lived threads and boundary alignment. Scheduler and system-call leaf samples alone cannot establish blocking time.

| Workload | Unit | Process | Main | Other threads | Event | State | Layout | Prepaint | Paint / scene | Renderer | Present / acquire | Other |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| Typing | key | 8.188 | 4.965 | 3.223 | 0.392 | 1.812 | 0.393 | 0.385 | 0.226 | 0.394 | 0.112 | 4.475 |
| Scroll | wheel step | 1.836 | 1.160 | 0.676 | 0.029 | — | 0.025 | 0.035 | 0.046 | 0.113 | 0.053 | 1.535 |
| Hover | mouse move | 2.558 | 2.041 | 0.516 | 0.152 | 0.000 | 0.412 | 0.133 | 0.180 | 0.131 | 0.064 | 1.484 |
| Drag | drag move | 2.195 | 1.398 | 0.797 | 0.136 | — | 0.111 | 0.028 | 0.044 | 0.123 | 0.048 | 1.707 |
| Log append | append | 4.544 | 3.493 | 1.051 | — | — | 0.593 | 0.295 | 1.035 | 0.406 | 0.163 | 2.050 |
| Focused idle | visible blink | 5.060 | 2.923 | 2.137 | — | — | 0.336 | 0.183 | 0.147 | 0.408 | 0.142 | 3.841 |

The hover sweep selected a new target row on every move, including its initial selection. The mouse-move row therefore also gives CPU per target-row change. The native handler counted moves before frame coalescing.

## Five questions

**Typing draws.** 599 draws for 598 handled operations (1.002 draws/operation). Between consecutive native handlers, 0 intervals had zero frame starts, 597 had one, and 0 had two or more (597 complete intervals). The interval test excludes the open first and last edges. The real workload did not exhibit the fixture’s two-draw pattern. No second draw occurred within a complete interval.

**Scroll draws.** 6,384 draws for 6,459 handled operations (0.988 draws/operation). Between consecutive native handlers, 75 intervals had zero frame starts, 6,383 had one, and 0 had two or more (6,458 complete intervals). The interval test excludes the open first and last edges. The real workload did not exhibit the fixture’s two-draw pattern. No second draw occurred within a complete interval.

**Fold traversal.** 575 of 575 accepted worker fold results visited zero syntax-tree nodes. The maximum was 0. A full walk on every accepted edit is contradicted by these data. The worker also performs changed-range queries and other parsing. Samples in those routines cannot be assigned to fold traversal. Cancelled or unapplied worker results are outside the acceptance counter.

**Caret blink.** The caret’s painted quad changed visibility 116 times in 464 passive checks, with 0 missing or unfocused observations. There were 116 draws, no posted input, and 5.060 process CPU ms per blink. The views that rendered were `gpui_base::input::state::InputBaseState<gpui_base::input::kind::InputMode>` (116), `rustui::runtime::component_host::ComponentHost<rustui_lab::g0::Benchmark>` (116). The host body rendered 116 times while the field value stayed constant. The probe reads at 125 ms intervals and never requests a draw.

**Hover.** 6,401 handled moves yielded 6,400 changes of target row following the first target. The RustUI delegate built 167,778 rows across 6,214 draws, or 27.0 rows/draw and 26.21 rows per first or changed target. The fixture keeps the row data unchanged; the pointer leaves one row and enters another. Target changes precede coalescing, so they need not all become displayed highlights.

**Append.** For 600 new lines the virtual list rendered 576 times, copied 748,800 existing and new line handles (1248.0/append), and built 19,069 rows (31.78/append). Following the bottom changes the visible rows’ positions. Copying the entire backing vector is separable from that work. The 5,000-row scroll fixture likewise copied 31,920,000 handles and built 13,982 rows. These vector copies are in the Lab fixture.

## Unnecessary work and proposed P2 tickets

**DEFERRED — micro (≈0.2 ms/hover move, hover only).** This owner decision applies jointly to REUSE_LIST_SOURCE, REUSE_LITERAL_LABELS and REUSE_UNCHANGED_ROWS.

Ranking is by the sampled CPU per operation associated with redundant work. Savings are hypotheses for a future paired test. Call sites under the same stack are counted only once within an estimate. The three rows separate constructing the source, resolving its labels and constructing visible row elements.

| Rank / proposed switch (default off) | Cause and proposed change | Savings basis (CPU ms/hover move) | Oracle |
| --- | --- | --- | --- |
| 1 · `RUSTUI_P2_REUSE_LIST_SOURCE` | Benchmark::body passes an unchanged immutable 5,000-label source to ListView::new on every hover render. Preserve an immutable source identity and validate it on replacement. Keep the generic iterator path for new or mutable sources. | 0.101 sampled in collection (0.082) and nonempty-label validation (0.019). Expected ceiling ≈0.10 for this fixture, before the revision check. | Compare row text, selection, accessibility labels and geometry before/after hover, replacement, insertion and reordering. Invalid labels must still be rejected. |
| 2 · `RUSTUI_P2_REUSE_LITERAL_LABELS` | resolve_list_items copies all literal strings every time it runs. Reuse the retained resolved labels for unchanged source and locale revisions, including the no-localization case. | 0.062 at the literal-clone call site (list.rs:86). Expected ceiling ≈0.06 here. | Compare raw, localized and suffixed rows, locale switches, same-length replacements, filtering and selected-item identity with a fresh rebuild. |
| 3 · `RUSTUI_P2_REUSE_UNCHANGED_ROWS` | The string-list delegate reconstructs every visible row on hover. Reuse unchanged row content while allowing old/new hover styles, selection, scrolling and per-row listeners to update. | 0.041 inclusive row-construction CPU. At the observed 27 rows/draw, retaining all but two suggests up to 0.038, assuming equal row cost. | Compare old/new row pixels, selection, hit testing, accessibility and scrolled-in labels against fresh rows across nested, disabled and keyboard-selected lists. |

The Lab backing-vector clone ranks below these items at 0.0043 sampled ms/wheel step and 0.0123 ms/append. No structural fold-walk change is supported by these typing results. The measurements do not establish a before/after gain for any proposal.

## Top functions

Ten named functions per workload, ranked separately by CPU at the leaf and anywhere on the stack, in ms/operation. Inclusive costs overlap. Equal inclusive values commonly belong to nested entry-point wrappers. Lab instructions use the frozen executable’s matching dSYM including inlines. System libraries use Samply’s saved symbols; where source is unavailable the image identifies the implementation. Opaque addresses that would otherwise appear in a top ten are listed after the respective table.

<details><summary>Typing · key</summary>

| Rank | Self · function and source | CPU | Inclusive · function and source | CPU |
| --- | --- | --- | --- | --- |
| 1 | `mach_msg2_trap` · `/usr/lib/system/libsystem_kernel.dylib` | 1.496 | `<&dyn core::ops::function::Fn<(), Output = i32> + core::marker::Sync + core::panic::unwind_safe::RefUnwindSafe as core::ops::function::FnOnce<()>>::call_once` · `rust/library/core/src/ops/function.rs` | 4.965 |
| 2 | `__workq_kernreturn` · `/usr/lib/system/libsystem_kernel.dylib` | 1.485 | `<gpui_macos::platform::MacPlatform as gpui::platform::Platform>::run` · `crates/rustui-gpui-fast-macos/src/platform.rs` | 4.965 |
| 3 | `_platform_memmove` · `/usr/lib/system/libsystem_platform.dylib` | 0.288 | `__invoke<()>` · `encode.rs` | 4.965 |
| 4 | `ts_subtree_get_changed_ranges` · `lab-work-profile` | 0.196 | `autoreleasepool<(), gpui_macos::platform::{impl#1}::run::{closure_env#0}>` · `autorelease.rs` | 4.965 |
| 5 | `iterator_descend` · `lab-work-profile` | 0.166 | `call_once<fn(), ()>` · `rust/library/core/src/ops/function.rs` | 4.965 |
| 6 | `ts_query_cursor__advance` · `lab-work-profile` | 0.162 | `main` · `lab-work-profile` | 4.965 |
| 7 | `ts_subtree_summarize_children` · `lab-work-profile` | 0.116 | `run<rustui::runtime::application::{impl#1}::run::{closure_env#2}<rustui_lab::g0::RootBridge>>` · `crates/rustui-gpui-fast/src/app.rs` | 4.965 |
| 8 | `iterator_advance` · `lab-work-profile` | 0.103 | `run<rustui_lab::g0::RootBridge>` · `crates/rustui/src/runtime/application.rs` | 4.965 |
| 9 | `ts_tree_cursor_child_iterator_next` · `lab-work-profile` | 0.077 | `rustui_lab::g0::run_cli` · `apps/rustui-lab/src/g0.rs` | 4.965 |
| 10 | `ts_tree_cursor_current_status` · `lab-work-profile` | 0.060 | `rustui_lab::main` · `apps/rustui-lab/src/main.rs` | 4.965 |

</details>

<details><summary>Scroll · wheel step</summary>

| Rank | Self · function and source | CPU | Inclusive · function and source | CPU |
| --- | --- | --- | --- | --- |
| 1 | `mach_msg2_trap` · `/usr/lib/system/libsystem_kernel.dylib` | 0.839 | `<&dyn core::ops::function::Fn<(), Output = i32> + core::marker::Sync + core::panic::unwind_safe::RefUnwindSafe as core::ops::function::FnOnce<()>>::call_once` · `rust/library/core/src/ops/function.rs` | 1.160 |
| 2 | `__workq_kernreturn` · `/usr/lib/system/libsystem_kernel.dylib` | 0.545 | `<gpui_macos::platform::MacPlatform as gpui::platform::Platform>::run` · `crates/rustui-gpui-fast-macos/src/platform.rs` | 1.160 |
| 3 | `kevent_id` · `/usr/lib/system/libsystem_kernel.dylib` | 0.021 | `__invoke<()>` · `encode.rs` | 1.160 |
| 4 | `_platform_memmove` · `/usr/lib/system/libsystem_platform.dylib` | 0.010 | `autoreleasepool<(), gpui_macos::platform::{impl#1}::run::{closure_env#0}>` · `autorelease.rs` | 1.160 |
| 5 | `__kdebug_trace64` · `/usr/lib/system/libsystem_kernel.dylib` | 0.008 | `call_once<fn(), ()>` · `rust/library/core/src/ops/function.rs` | 1.160 |
| 6 | `kevent_qos` · `/usr/lib/system/libsystem_kernel.dylib` | 0.006 | `main` · `lab-work-profile` | 1.160 |
| 7 | `mach_absolute_time` · `/usr/lib/system/libsystem_kernel.dylib` | 0.004 | `run<rustui::runtime::application::{impl#1}::run::{closure_env#2}<rustui_lab::g0::RootBridge>>` · `crates/rustui-gpui-fast/src/app.rs` | 1.160 |
| 8 | `_platform_memset` · `/usr/lib/system/libsystem_platform.dylib` | 0.004 | `run<rustui_lab::g0::RootBridge>` · `crates/rustui/src/runtime/application.rs` | 1.160 |
| 9 | `start_wqthread` · `/usr/lib/system/libsystem_pthread.dylib` | 0.003 | `rustui_lab::g0::run_cli` · `apps/rustui-lab/src/g0.rs` | 1.160 |
| 10 | `write<gpui_shared_string::SharedString>` · `rust/library/core/src/mem/maybe_uninit.rs` | 0.002 | `rustui_lab::main` · `apps/rustui-lab/src/main.rs` | 1.160 |

Unresolved image offsets in the raw top ten: self: `0x1ec38` · `/System/Library/Frameworks/IOKit.framework/Versions/A/IOKit` (0.012).

</details>

<details><summary>Hover · mouse move</summary>

| Rank | Self · function and source | CPU | Inclusive · function and source | CPU |
| --- | --- | --- | --- | --- |
| 1 | `mach_msg2_trap` · `/usr/lib/system/libsystem_kernel.dylib` | 0.698 | `<&dyn core::ops::function::Fn<(), Output = i32> + core::marker::Sync + core::panic::unwind_safe::RefUnwindSafe as core::ops::function::FnOnce<()>>::call_once` · `rust/library/core/src/ops/function.rs` | 2.041 |
| 2 | `__workq_kernreturn` · `/usr/lib/system/libsystem_kernel.dylib` | 0.488 | `<gpui_macos::platform::MacPlatform as gpui::platform::Platform>::run` · `crates/rustui-gpui-fast-macos/src/platform.rs` | 2.041 |
| 3 | `_platform_memmove` · `/usr/lib/system/libsystem_platform.dylib` | 0.077 | `__invoke<()>` · `encode.rs` | 2.041 |
| 4 | `kevent_id` · `/usr/lib/system/libsystem_kernel.dylib` | 0.029 | `autoreleasepool<(), gpui_macos::platform::{impl#1}::run::{closure_env#0}>` · `autorelease.rs` | 2.041 |
| 5 | `__kdebug_trace64` · `/usr/lib/system/libsystem_kernel.dylib` | 0.014 | `call_once<fn(), ()>` · `rust/library/core/src/ops/function.rs` | 2.041 |
| 6 | `mach_absolute_time` · `/usr/lib/system/libsystem_kernel.dylib` | 0.009 | `main` · `lab-work-profile` | 2.041 |
| 7 | `_platform_memcmp` · `/usr/lib/system/libsystem_platform.dylib` | 0.009 | `run<rustui::runtime::application::{impl#1}::run::{closure_env#2}<rustui_lab::g0::RootBridge>>` · `crates/rustui-gpui-fast/src/app.rs` | 2.041 |
| 8 | `add_to_hash` · `lib.rs` | 0.007 | `run<rustui_lab::g0::RootBridge>` · `crates/rustui/src/runtime/application.rs` | 2.041 |
| 9 | `default` · `crates/rustui-gpui-fast/src/style.rs` | 0.006 | `rustui_lab::g0::run_cli` · `apps/rustui-lab/src/g0.rs` | 2.041 |
| 10 | `_kernelrpc_mach_port_insert_member_trap` · `/usr/lib/system/libsystem_kernel.dylib` | 0.006 | `rustui_lab::main` · `apps/rustui-lab/src/main.rs` | 2.041 |

Unresolved image offsets in the raw top ten: self: `0x339c0` · `/usr/lib/system/libsystem_malloc.dylib` (0.026), self: `0x8b0c` · `/usr/lib/system/libdyld.dylib` (0.012), self: `0x1ec38` · `/System/Library/Frameworks/IOKit.framework/Versions/A/IOKit` (0.011), self: `0x3c110` · `/usr/lib/system/libsystem_malloc.dylib` (0.009).

</details>

<details><summary>Drag · drag move</summary>

| Rank | Self · function and source | CPU | Inclusive · function and source | CPU |
| --- | --- | --- | --- | --- |
| 1 | `__workq_kernreturn` · `/usr/lib/system/libsystem_kernel.dylib` | 0.748 | `<&dyn core::ops::function::Fn<(), Output = i32> + core::marker::Sync + core::panic::unwind_safe::RefUnwindSafe as core::ops::function::FnOnce<()>>::call_once` · `rust/library/core/src/ops/function.rs` | 1.398 |
| 2 | `mach_msg2_trap` · `/usr/lib/system/libsystem_kernel.dylib` | 0.629 | `<gpui_macos::platform::MacPlatform as gpui::platform::Platform>::run` · `crates/rustui-gpui-fast-macos/src/platform.rs` | 1.398 |
| 3 | `kevent_id` · `/usr/lib/system/libsystem_kernel.dylib` | 0.029 | `__invoke<()>` · `encode.rs` | 1.398 |
| 4 | `_platform_memmove` · `/usr/lib/system/libsystem_platform.dylib` | 0.020 | `autoreleasepool<(), gpui_macos::platform::{impl#1}::run::{closure_env#0}>` · `autorelease.rs` | 1.398 |
| 5 | `__kdebug_trace64` · `/usr/lib/system/libsystem_kernel.dylib` | 0.017 | `call_once<fn(), ()>` · `rust/library/core/src/ops/function.rs` | 1.398 |
| 6 | `kevent_qos` · `/usr/lib/system/libsystem_kernel.dylib` | 0.007 | `main` · `lab-work-profile` | 1.398 |
| 7 | `start_wqthread` · `/usr/lib/system/libsystem_pthread.dylib` | 0.007 | `run<rustui::runtime::application::{impl#1}::run::{closure_env#2}<rustui_lab::g0::RootBridge>>` · `crates/rustui-gpui-fast/src/app.rs` | 1.398 |
| 8 | `mach_absolute_time` · `/usr/lib/system/libsystem_kernel.dylib` | 0.005 | `run<rustui_lab::g0::RootBridge>` · `crates/rustui/src/runtime/application.rs` | 1.398 |
| 9 | `_platform_strlen` · `/usr/lib/system/libsystem_platform.dylib` | 0.004 | `rustui_lab::g0::run_cli` · `apps/rustui-lab/src/g0.rs` | 1.398 |
| 10 | `_platform_memset` · `/usr/lib/system/libsystem_platform.dylib` | 0.003 | `rustui_lab::main` · `apps/rustui-lab/src/main.rs` | 1.398 |

Unresolved image offsets in the raw top ten: self: `0x1ec38` · `/System/Library/Frameworks/IOKit.framework/Versions/A/IOKit` (0.020), self: `0x33b6c` · `/usr/lib/system/libsystem_malloc.dylib` (0.005).

</details>

<details><summary>Log append · append</summary>

| Rank | Self · function and source | CPU | Inclusive · function and source | CPU |
| --- | --- | --- | --- | --- |
| 1 | `__workq_kernreturn` · `/usr/lib/system/libsystem_kernel.dylib` | 0.963 | `<&dyn core::ops::function::Fn<(), Output = i32> + core::marker::Sync + core::panic::unwind_safe::RefUnwindSafe as core::ops::function::FnOnce<()>>::call_once` · `rust/library/core/src/ops/function.rs` | 3.493 |
| 2 | `mach_msg2_trap` · `/usr/lib/system/libsystem_kernel.dylib` | 0.690 | `<gpui_macos::platform::MacPlatform as gpui::platform::Platform>::run` · `crates/rustui-gpui-fast-macos/src/platform.rs` | 3.493 |
| 3 | `_platform_memmove` · `/usr/lib/system/libsystem_platform.dylib` | 0.098 | `__invoke<()>` · `encode.rs` | 3.493 |
| 4 | `kevent_id` · `/usr/lib/system/libsystem_kernel.dylib` | 0.088 | `autoreleasepool<(), gpui_macos::platform::{impl#1}::run::{closure_env#0}>` · `autorelease.rs` | 3.493 |
| 5 | `add_to_hash` · `lib.rs` | 0.065 | `call_once<fn(), ()>` · `rust/library/core/src/ops/function.rs` | 3.493 |
| 6 | `core::ptr::drop_glue::<[gpui::scene::PaintOperation]>` · `rust/library/core/src/ptr/mod.rs` | 0.051 | `main` · `lab-work-profile` | 3.493 |
| 7 | `gpui::fast::layers::tiles::hash_primitive` · `crates/rustui-gpui-fast/src/fast/layers/tiles.rs` | 0.044 | `run<rustui::runtime::application::{impl#1}::run::{closure_env#2}<rustui_lab::g0::RootBridge>>` · `crates/rustui-gpui-fast/src/app.rs` | 3.493 |
| 8 | `eq` · `crates/rustui-gpui-fast/src/text_system.rs` | 0.043 | `run<rustui_lab::g0::RootBridge>` · `crates/rustui/src/runtime/application.rs` | 3.493 |
| 9 | `write<gpui::scene::PaintOperation>` · `rust/library/core/src/ptr/mod.rs` | 0.041 | `rustui_lab::g0::run_cli` · `apps/rustui-lab/src/g0.rs` | 3.493 |
| 10 | `gpui::fast::layers::tiles::part_tile_hashes` · `crates/rustui-gpui-fast/src/fast/layers/tiles.rs` | 0.029 | `rustui_lab::main` · `apps/rustui-lab/src/main.rs` | 3.493 |

Unresolved image offsets in the raw top ten: self: `0x33b6c` · `/usr/lib/system/libsystem_malloc.dylib` (0.060), inclusive: `0x244dcf` · `/System/Library/Frameworks/Carbon.framework/Versions/A/Frameworks/HIToolbox.framework/Versions/A/HIToolbox` (3.493), inclusive: `0x2cb6f` · `/System/Library/Frameworks/AppKit.framework/Versions/C/AppKit` (3.493), inclusive: `0x37b14b` · `/System/Library/Frameworks/AppKit.framework/Versions/C/AppKit` (3.493), inclusive: `0x39803` · `/System/Library/Frameworks/AppKit.framework/Versions/C/AppKit` (3.493), inclusive: `0x8c85e7` · `/System/Library/Frameworks/AppKit.framework/Versions/C/AppKit` (3.493), inclusive: `0x8c8af7` · `/System/Library/Frameworks/AppKit.framework/Versions/C/AppKit` (3.493).

</details>

<details><summary>Focused idle · visible blink</summary>

| Rank | Self · function and source | CPU | Inclusive · function and source | CPU |
| --- | --- | --- | --- | --- |
| 1 | `__workq_kernreturn` · `/usr/lib/system/libsystem_kernel.dylib` | 2.037 | `<&dyn core::ops::function::Fn<(), Output = i32> + core::marker::Sync + core::panic::unwind_safe::RefUnwindSafe as core::ops::function::FnOnce<()>>::call_once` · `rust/library/core/src/ops/function.rs` | 2.927 |
| 2 | `mach_msg2_trap` · `/usr/lib/system/libsystem_kernel.dylib` | 1.340 | `<gpui_macos::platform::MacPlatform as gpui::platform::Platform>::run` · `crates/rustui-gpui-fast-macos/src/platform.rs` | 2.927 |
| 3 | `kevent_id` · `/usr/lib/system/libsystem_kernel.dylib` | 0.049 | `__invoke<()>` · `encode.rs` | 2.927 |
| 4 | `_platform_memmove` · `/usr/lib/system/libsystem_platform.dylib` | 0.044 | `autoreleasepool<(), gpui_macos::platform::{impl#1}::run::{closure_env#0}>` · `autorelease.rs` | 2.927 |
| 5 | `__kdebug_trace64` · `/usr/lib/system/libsystem_kernel.dylib` | 0.027 | `call_once<fn(), ()>` · `rust/library/core/src/ops/function.rs` | 2.927 |
| 6 | `_platform_memset` · `/usr/lib/system/libsystem_platform.dylib` | 0.026 | `main` · `lab-work-profile` | 2.927 |
| 7 | `<gpui_apple::dispatcher::AppleDispatcher as gpui::platform::PlatformDispatcher>::dispatch` · `crates/rustui-gpui-fast-apple/src/dispatcher.rs` | 0.026 | `run<rustui::runtime::application::{impl#1}::run::{closure_env#2}<rustui_lab::g0::RootBridge>>` · `crates/rustui-gpui-fast/src/app.rs` | 2.927 |
| 8 | `core::ptr::drop_glue::<gpui::fast::interactivity::LazyVec<(core::any::TypeId, gpui::elements::div::GroupStyle)>>` · `rust/library/core/src/ptr/mod.rs` | 0.021 | `run<rustui_lab::g0::RootBridge>` · `crates/rustui/src/runtime/application.rs` | 2.927 |
| 9 | `core::ptr::drop_glue::<gpui::fast::interactivity::Aria>` · `rust/library/core/src/ptr/mod.rs` | 0.021 | `rustui_lab::g0::run_cli` · `apps/rustui-lab/src/g0.rs` | 2.927 |
| 10 | `trailing_zeros` · `rust/library/core/src/num/nonzero.rs` | 0.017 | `rustui_lab::main` · `apps/rustui-lab/src/main.rs` | 2.927 |

Unresolved image offsets in the raw top ten: self: `0x850` · `/usr/lib/objc/libobjcMsgSend2.dylib` (0.037), self: `0x1ec38` · `/System/Library/Frameworks/IOKit.framework/Versions/A/IOKit` (0.027), self: `0x455c0` · `/System/Library/Frameworks/CoreFoundation.framework/Versions/A/CoreFoundation` (0.026), inclusive: `0x244dcf` · `/System/Library/Frameworks/Carbon.framework/Versions/A/Frameworks/HIToolbox.framework/Versions/A/HIToolbox` (2.927), inclusive: `0x2cb6f` · `/System/Library/Frameworks/AppKit.framework/Versions/C/AppKit` (2.927), inclusive: `0x37b14b` · `/System/Library/Frameworks/AppKit.framework/Versions/C/AppKit` (2.927), inclusive: `0x39803` · `/System/Library/Frameworks/AppKit.framework/Versions/C/AppKit` (2.927), inclusive: `0x8c85e7` · `/System/Library/Frameworks/AppKit.framework/Versions/C/AppKit` (2.927), inclusive: `0x8c8af7` · `/System/Library/Frameworks/AppKit.framework/Versions/C/AppKit` (2.927).

</details>

## Appendix A · Capture load

All percentages below use one core. Start and end each cover a ten-second sample outside the timed workload. WindowServer and kernel_task are excluded and listed separately for the timed window. No accepted capture reported thermal or performance throttling. All measured profiles were loaded. Raw profiles and frame logs are local artifacts.

**Initial probes**

| Run | Start | Window | End | WindowServer | kernel_task | Result | Start top five | End top five |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| typing 1 | 197.96% | 186.57% | 167.31% | 26.6% | 13.2% | loaded | mds 15.5% (PID 16293), Activity Monitor 15.4% (PID 35496), spindump 11.1% (PID 1384), mdworker_shared 7.8% (PID 35486), mdworker_shared 7.3% (PID 35472) | spindump 23.2% (PID 1384), mds 21.0% (PID 16293), mdworker_shared 9.1% (PID 35597), mdworker_shared 7.6% (PID 35596), mdworker_shared 7.4% (PID 35595) |
| scroll 1 | 203.99% | — | — | — | — | background 203.99% exceeds 200% of one core | spindump 83.0% (PID 1384), duetexpertd 37.5% (PID 1223), bird 16.6% (PID 1031), mds_stores 14.9% (PID 16295), cloudd 4.4% (PID 972) | — |
| scroll 2 | 177.07% | 163.02% | 130.19% | 43.5% | 18.2% | loaded | mds_stores 122.8% (PID 16295), bird 15.5% (PID 1031), fileproviderd 7.2% (PID 1032), contactsd 5.0% (PID 1894), cloudd 4.5% (PID 972) | mds 33.6% (PID 16293), contextstored 19.1% (PID 590), mds_stores 8.6% (PID 16295), mdworker_shared 6.1% (PID 35738), mdworker_shared 5.2% (PID 35744) |
| hover 1 | 169.64% | 181.54% | 170.84% | 46.6% | 18.2% | loaded | mds_stores 30.1% (PID 16295), mds 20.2% (PID 16293), contextstored 8.4% (PID 590), mdworker_shared 6.2% (PID 35764), cloudd 5.7% (PID 972) | mds 16.3% (PID 16293), mds_stores 11.0% (PID 16295), mdworker_shared 10.4% (PID 35745), mdworker_shared 10.0% (PID 35803), mdworker_shared 8.9% (PID 35735) |
| drag 1 | 154.78% | 148.11% | 112.80% | 46.9% | 19.8% | loaded | mds 16.7% (PID 16293), mdworker_shared 10.2% (PID 35740), mdworker_shared 9.6% (PID 35745), mdworker_shared 9.6% (PID 35842), mdworker_shared 9.3% (PID 35735) | mds 48.1% (PID 16293), contextstored 32.6% (PID 590), mds_stores 12.8% (PID 16295), WidgetRenderer_Activities 3.5% (PID 18412), mdworker_shared 2.9% (PID 35917) |
| log 1 | 142.54% | 124.97% | 138.44% | 23.4% | 14.9% | loaded | mds 42.3% (PID 16293), contextstored 27.4% (PID 590), mds_stores 11.8% (PID 16295), cloudd 4.6% (PID 972), wifianalyticsd 3.8% (PID 802) | mds 44.8% (PID 16293), contextstored 33.8% (PID 590), mds_stores 18.4% (PID 16295), WidgetRenderer_Activities 3.3% (PID 18412), com.apple.DriverKit-AppleBCMWLAN 2.8% (PID 768) |
| idle 1 | 137.58% | — | — | — | — | No measurement: warmup field did not receive input | mds 46.7% (PID 16293), contextstored 31.2% (PID 590), bird 15.0% (PID 1031), mds_stores 12.0% (PID 16295), fileproviderd 4.1% (PID 1032) | — |

**Focused-idle verification**

| Run | Start | Window | End | WindowServer | kernel_task | Result | Start top five | End top five |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| idle 1 | 113.21% | 164.03% | 166.25% | 21.2% | 13.2% | loaded | mds_stores 97.9% (PID 16295), WidgetRenderer_Activities 3.6% (PID 18412), com.apple.DriverKit-AppleBCMWLAN 1.0% (PID 768), AXVisualSupportAgent 0.8% (PID 1059), ControlCenter 0.6% (PID 1312) | mds_stores 68.9% (PID 16295), mds 31.6% (PID 16293), contextstored 20.4% (PID 590), WidgetRenderer_Activities 3.5% (PID 18412), launchd 1.1% (PID 1) |

**Framework counters**

| Run | Start | Window | End | WindowServer | kernel_task | Result | Start top five | End top five |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| typing 1 | 168.23% | 179.41% | 165.55% | 24.3% | 14.9% | loaded | syspolicyd 85.0% (PID 716), CGPDFService 8.8% (PID 40221), CGPDFService 8.7% (PID 40229), CGPDFService 8.7% (PID 40230), CGPDFService 8.7% (PID 40222) | CGPDFService 18.5% (PID 40223), CGPDFService 18.4% (PID 40229), CGPDFService 18.4% (PID 40222), CGPDFService 18.3% (PID 40220), CGPDFService 18.2% (PID 40230) |
| scroll 1 | 157.49% | 188.53% | 158.98% | 43.0% | 21.5% | loaded | CGPDFService 19.5% (PID 40220), CGPDFService 19.3% (PID 40223), CGPDFService 19.2% (PID 40229), CGPDFService 18.9% (PID 40208), CGPDFService 18.8% (PID 40221) | CGPDFService 20.9% (PID 40229), CGPDFService 20.7% (PID 40220), CGPDFService 20.6% (PID 40223), CGPDFService 20.5% (PID 40230), CGPDFService 20.5% (PID 40222) |
| hover 1 | 157.83% | 173.42% | 157.04% | 46.7% | 24.8% | loaded | CGPDFService 23.8% (PID 40208), CGPDFService 19.8% (PID 40222), CGPDFService 19.8% (PID 40220), CGPDFService 19.7% (PID 40230), CGPDFService 19.7% (PID 40223) | CGPDFService 21.3% (PID 40230), CGPDFService 21.3% (PID 40220), CGPDFService 21.2% (PID 40229), CGPDFService 21.1% (PID 40223), CGPDFService 21.1% (PID 40222) |
| drag 1 | 176.00% | 163.69% | 162.62% | 47.7% | 28.1% | loaded | CGPDFService 20.2% (PID 40222), CGPDFService 20.1% (PID 40223), CGPDFService 20.1% (PID 40229), CGPDFService 20.0% (PID 40221), CGPDFService 20.0% (PID 40220) | CGPDFService 19.8% (PID 40230), CGPDFService 19.7% (PID 40223), CGPDFService 19.6% (PID 40229), CGPDFService 19.6% (PID 40222), CGPDFService 19.6% (PID 40221) |
| log 1 | 157.67% | 159.98% | 161.88% | 19.5% | 19.8% | loaded | CGPDFService 21.1% (PID 40229), CGPDFService 21.1% (PID 40220), CGPDFService 21.0% (PID 40221), CGPDFService 20.9% (PID 40223), CGPDFService 20.9% (PID 40222) | CGPDFService 21.6% (PID 40230), CGPDFService 21.4% (PID 40222), CGPDFService 21.3% (PID 40221), CGPDFService 20.4% (PID 40229), CGPDFService 20.3% (PID 40220) |
| idle 1 | 165.91% | 169.39% | 168.28% | 18.6% | 18.2% | loaded | CGPDFService 21.3% (PID 40229), CGPDFService 21.2% (PID 40222), CGPDFService 21.2% (PID 40230), CGPDFService 21.2% (PID 40220), CGPDFService 21.0% (PID 40221) | CGPDFService 21.5% (PID 40594), CGPDFService 21.5% (PID 40593), CGPDFService 21.4% (PID 40592), CGPDFService 21.3% (PID 40591), CGPDFService 21.2% (PID 40595) |

**Final frozen build**

| Run | Start | Window | End | WindowServer | kernel_task | Result | Start top five | End top five |
| --- | --- | --- | --- | --- | --- | --- | --- | --- |
| typing 1 | 26.96% | 49.67% | 26.08% | 21.3% | 11.6% | loaded | cloudd 6.0% (PID 972), UsageTrackingAgent 5.0% (PID 1006), nsurlsessiond 1.7% (PID 963), com.apple.DriverKit-AppleBCMWLAN 1.3% (PID 768), AXVisualSupportAgent 0.8% (PID 1059) | mobileassetd 11.2% (PID 698), modelcatalogd 5.7% (PID 815), launchd 4.5% (PID 1), dasd 1.2% (PID 605), opendirectoryd 0.9% (PID 592) |
| scroll 1 | 8.07% | 29.96% | 10.56% | 42.8% | 14.9% | loaded | cloudd 1.0% (PID 972), AXVisualSupportAgent 0.8% (PID 1059), com.apple.DriverKit-AppleBCMWLAN 0.8% (PID 768), ControlCenter 0.5% (PID 1312), airportd 0.5% (PID 686) | launchd 5.0% (PID 1), dasd 1.2% (PID 605), cfprefsd 0.8% (PID 627), AXVisualSupportAgent 0.8% (PID 1059), com.apple.DriverKit-AppleBCMWLAN 0.8% (PID 768) |
| hover 1 | 12.07% | 20.30% | 68.50% | 45.9% | 13.2% | loaded | IntelligencePlatformComputeService 2.0% (PID 41911), BiomeAgent 0.9% (PID 956), AXVisualSupportAgent 0.8% (PID 1059), dasd 0.7% (PID 605), com.apple.DriverKit-AppleBCMWLAN 0.6% (PID 768) | bird 17.0% (PID 1031), cloudd 6.0% (PID 972), IntelligencePlatformComputeService 4.7% (PID 41911), fileproviderd 4.3% (PID 1032), launchd 3.0% (PID 1) |
| drag 1 | 41.31% | 17.99% | 82.96% | 46.6% | 14.9% | loaded | bird 15.6% (PID 1031), fileproviderd 7.5% (PID 1032), cloudd 5.4% (PID 972), nsurlsessiond 1.4% (PID 963), com.apple.DriverKit-AppleBCMWLAN 0.8% (PID 768) | duetexpertd 48.5% (PID 1223), launchd 5.1% (PID 1), bird 4.3% (PID 1031), cloudd 4.1% (PID 972), fileproviderd 2.0% (PID 1032) |
| log 1 | 34.22% | 21.66% | 12.41% | 19.9% | 11.6% | loaded | bird 14.6% (PID 1031), cloudd 4.0% (PID 972), fileproviderd 3.8% (PID 1032), nsurlsessiond 1.0% (PID 963), com.apple.DriverKit-AppleBCMWLAN 1.0% (PID 768) | AXVisualSupportAgent 0.9% (PID 1059), duetexpertd 0.8% (PID 1223), com.apple.DriverKit-AppleBCMWLAN 0.8% (PID 768), ControlCenter 0.7% (PID 1312), locationd 0.6% (PID 601) |
| idle 1 | 8.99% | 21.56% | 15.78% | 18.2% | 9.9% | loaded | cloudd 4.8% (PID 972), launchd 4.4% (PID 1), nsurlsessiond 1.0% (PID 963), AXVisualSupportAgent 0.8% (PID 1059), com.apple.DriverKit-AppleBCMWLAN 0.8% (PID 768) | wifianalyticsd 0.9% (PID 802), com.apple.DriverKit-AppleBCMWLAN 0.9% (PID 768), runningboardd 0.8% (PID 637), AXVisualSupportAgent 0.8% (PID 1059), dasd 0.7% (PID 605) |

## Reproduction and probe scope

Build the unshipped Lab with the repository toolchain, release line tables, symbols retained, the normal native input helper linked, and Cargo feature `p2-counters`. Run `python3 scripts/perf/run_p2_audit.py <frozen-lab> <new-folder>`. For each accepted directory use `LLVM_SYMBOLIZER=<llvm-symbolizer> python3 scripts/perf/p2_profile.py <scene-directory> --binary <frozen-lab>` with the matching dSYM beside the executable. The runner activates `RUSTUI_P2_COUNTERS=1`. Configuration fingerprints, cumulative CPU samples and buffered event data are retained alongside each capture.

The diagnostic Lab uses the existing locked `gpui-pre-bench-metrics` counting allocator as an optional dependency. The normal release build reproduced all 443 packages in the notice snapshot; only metadata bindings changed. The only framework change is the reversible candidate [gpui-fast-p2-work-counters-v1-fast](../../patches/proposed/gpui-fast-p2-work-counters-v1-fast.json), listed at the end of the damage and latency candidate stacks. The existing diagnostic GPUI Cargo feature `test-support` compiles the hooks in App::notify, entity rendering, Window::draw, TaffyLayoutEngine, element prepaint and scene insertion/replay. The unshipped Lab feature forwards it through RustUI. The runtime switch enables counting within a diagnostic build. Cargo’s normal release dependency tree for Lab excludes GPUI test support. The existing Kit fold-cache record supplied the worker evidence. Ordinary builds omit the new hooks and counting allocator. The approved patch stacks and release verification rules are unchanged.

Validation on the frozen revision covered all 1,875 passing tests in `scripts/check.sh` (7 ignored, 0 failed), the nine native Metal proofs, and candidate-mode source verification. Both Fast candidate stacks replayed and reversed successfully, and all five owned Fast copies matched their sources.
