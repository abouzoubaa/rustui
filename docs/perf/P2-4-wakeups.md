# P2-4 · What wakes RustUI during input?

The steady idle caret needs one native timer per blink. Its background waiter accounted for two extra executor submissions per blink, and removing it preserved all 115 visible transitions and their timing. Applying that same change during typing raised p95 latency by 4.26 ms. In drag, removing two submissions per move preserved geometry but increased the largest screen step. Only the idle case earns a follow-up.

## Method

The five workloads ran for 60 seconds with the shipping G5 profile, display sync on, damage off, buffered frame logging, and a 1200 × 800 pt window at 2×. The diagnostic release build adds counters without changing these defaults. Before each window the runner launches the binary, waits 60 seconds, checks thermal state and samples background CPU for ten seconds. It repeats the thermal and load checks after the window. The profiling ceiling was 200% of one core and captures over 10% carry the loaded label. The five largest background processes at both boundaries are saved in each result. These individual diagnostics do not produce a performance or energy verdict. [Measurement rules](MEASUREMENT_RULES.md)

- Typing uses native Cocoa delivery to the 10,000-line editor. A separate process posts alternating insert/delete at 10 keys/s. The Lab’s 10 Hz measurement poll remains identifiable in the call-site inventory.
- Drag uses the external 120 Hz feeder from PR #201. The input timing loop and its spin are outside the measured process. Only the deadline trial runs the screen observer during drag. The native handler ledger and Metal display timestamps remain in both arms.
- During focused idle the screen observer verifies changes confined to the caret and the runner checks focus and zero inputs. The bare GPUI and empty RustUI host toggle the same 2 × 20 pt quad every 500 ms. Each comparison requires matched draws, submissions and screen-confirmed changes.
- Executor probes use the runnable’s tracked caller location. The diagnostic native library records calls in a bounded memory buffer and resolves return addresses after capture. The delayed-function trampoline records actual callbacks and forwards the original function and context. It uses preallocated storage. A full buffer invalidates the capture. Native dispatch counts cover the interposed cross-image entry points. Private dispatch-library calls and unrelated framework timer sources are outside that coverage.

The normal Lab dependency graph excludes GPUI test support. The two experimental switches select the same native deadline with a different waiter. They compile into test-support builds only and are off by default. A normal build expands each call to the original timer expression. Neither probe makes a shipping scheduler or editor change. [Executor and drag candidate](../../patches/proposed/gpui-fast-p2-wake-counts-v1-fast.json) · [Caret candidate](../../patches/proposed/gpui-kit-p24-caret-wake-trial-v1.json)

## Application counts

A key is a consumed native key-down. A blink and a minimal-host toggle must produce a visible screen change. A drag move is a callback handled inside the 60-second window. A frame is one CPU scene build. GPUI foreground, background and delayed submissions are subsets of native dispatch calls. A submission can wake a sleeping thread, enqueue work on an already-running thread, or be cancelled before the future body executes. The columns therefore cannot be added to estimate thread wakes.

| Workload | Operations | Foreground | Background | Timers requested | Timer callbacks fired | Dispatch async¹ | Dispatch sync | CA explicit commits | Frames built | Metal buffers committed | Drawables acquired |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 10k-line editor | 600 | 5420 | 5379 | 2391 | 2383 | 17419 | 787 | 0 | 600 | 600 | 600 |
| Focused caret | 115 | 346 | 232 | 116 | 116 | 1730 | 141 | 0 | 115 | 115 | 115 |
| Native drag | 7200 | 33972 | 27024 | 13515 | 13512 | 129733 | 7335 | 0 | 6155 | 6155 | 6155 |
| Bare GPUI quad | 120 | 241 | 242 | 121 | 121 | 1683 | 141 | 0 | 120 | 120 | 120 |
| Empty RustUI host quad | 120 | 241 | 242 | 121 | 121 | 1683 | 141 | 0 | 120 | 120 | 120 |

¹ Immediate asynchronous submissions through interposed dispatch entry points. Delayed submissions and firings are separate columns. The timer callback counter runs at entry to the native delayed function, including callbacks which find superseded work. Submissions before the sample can fire inside it, and late submissions can fire after it.

### Counts per operation

| Workload | Foreground | Background | Timers requested | Timer callbacks fired | Dispatch async¹ | Dispatch sync | CA explicit commits | Frames built | Metal buffers committed | Drawables acquired |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 10k-line editor | 9.033 | 8.965 | 3.985 | 3.972 | 29.032 | 1.312 | 0.000 | 1.000 | 1.000 | 1.000 |
| Focused caret | 3.009 | 2.017 | 1.009 | 1.009 | 15.043 | 1.226 | 0.000 | 1.000 | 1.000 | 1.000 |
| Native drag | 4.718 | 3.753 | 1.877 | 1.877 | 18.018 | 1.019 | 0.000 | 0.855 | 0.855 | 0.855 |
| Bare GPUI quad | 2.008 | 2.017 | 1.008 | 1.008 | 14.025 | 1.175 | 0.000 | 1.000 | 1.000 | 1.000 |
| Empty RustUI host quad | 2.008 | 2.017 | 1.008 | 1.008 | 14.025 | 1.175 | 0.000 | 1.000 | 1.000 | 1.000 |

### Counts per built frame

| Workload | Foreground | Background | Timers requested | Timer callbacks fired | Dispatch async¹ | Dispatch sync | CA explicit commits | Frames built | Metal buffers committed | Drawables acquired |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 10k-line editor | 9.033 | 8.965 | 3.985 | 3.972 | 29.032 | 1.312 | 0.000 | 1.000 | 1.000 | 1.000 |
| Focused caret | 3.009 | 2.017 | 1.009 | 1.009 | 15.043 | 1.226 | 0.000 | 1.000 | 1.000 | 1.000 |
| Native drag | 5.519 | 4.391 | 2.196 | 2.195 | 21.078 | 1.192 | 0.000 | 1.000 | 1.000 | 1.000 |
| Bare GPUI quad | 2.008 | 2.017 | 1.008 | 1.008 | 14.025 | 1.175 | 0.000 | 1.000 | 1.000 | 1.000 |
| Empty RustUI host quad | 2.008 | 2.017 | 1.008 | 1.008 | 14.025 | 1.175 | 0.000 | 1.000 | 1.000 | 1.000 |

### Compositor coverage

| Application call site | 10k-line editor | Focused caret | Native drag | Bare GPUI quad | Empty RustUI host quad |
| --- | --- | --- | --- | --- | --- |
| Explicit +[CATransaction commit] | 0 | 0 | 0 | 0 | 0 |
| Dispatch notification inside CA::Context::commit_transaction | 614 | 0 | 7199 | 0 | 0 |

All arms used synchronized Metal presentation. The first row counts the actual public application method. The second counts the observed dispatch call inside QuartzCore. Other internal transaction paths can commit without calling either site. The total number of implicit Core Animation commits is unmeasured. Each committed Metal command buffer was counted at the native method and independently cross-checked against GPUI’s committed drawable count.

## Kernel counters

Per-thread OS scheduling evidence: unavailable (Developer Tools access disabled). Instruments returned a DTServiceHub connection error for both a system executable and an independently built executable. DTrace required additional privileges. These are start/end deltas from TASK_EVENTS_INFO and TASK_POWER_INFO for the Lab PID only. Interrupt wakeups and platform-idle wakeups have narrower meanings than general scheduler wakeups.

| Workload | Context switches | Interrupt wakeups | Platform-idle wakeups | Context switches/op | Start / end background (% of one core) | Condition |
| --- | --- | --- | --- | --- | --- | --- |
| 10k-line editor | 25844 | 1164 | 7 | 43.07 | 17.36 / 107.98 | loaded |
| Focused caret | 3606 | 162 | 1 | 31.36 | 5.82 / 80.41 | loaded |
| Native drag | 188476 | 11346 | 165 | 26.18 | 19.23 / 8.85 | loaded |
| Bare GPUI quad | 3069 | 175 | 2 | 25.57 | 14.23 / 26.31 | loaded |
| Empty RustUI host quad | 2884 | 143 | 0 | 24.03 | 61.77 / 27.97 | loaded |

## Where the queue activity originates

P2-1 sampled 2.935 ms/key, 1.952 ms/blink and 1.343 ms/drag move in the two self-time leaves mach_msg2_trap and __workq_kernreturn combined. An OS wake can serve work from several sites. The rankings below use each source’s share of GPUI submissions as a measure of exposure. The traces cannot assign an exact share of those milliseconds to any caller. [P2-1 CPU attribution](P2-1-unexplained-cpu.md)

| Source | Workload | Foreground | Background | Delayed | Share of GPUI submissions |
| --- | --- | --- | --- | --- | --- |
| Synthetic drag repeat timer | drag | 14398 | 14398 | 7200 | 48.3% |
| Frame deadline arm | drag | 11694 | 11669 | 5836 | 39.2% |
| Caret schedule during typing | typing | 2100 | 2998 | 1500 | 50.0% |
| Focused caret schedule | idle | 230 | 230 | 115 | 82.9% |
| Highlight result notification | typing | 1200 | 600 | 0 | 13.6% |
| Minimal-control toggle/end timer | bare | 121 | 242 | 121 | 80.1% |

The native drag timer preserves stationary drag replay and autoscroll. A newer move invalidates the older replay. The repeat deadline still reaches its native callback. The trial removes the extra background task that waited for the deadline. The cursor similarly needs its deadline for pause, idle and focus behavior. Its trial changes only which future the foreground task awaits. Frame-pacing and renderer submission sites downstream of an admitted draw remain needed. The minimal host comparison measures one known visible change per half-second in each arm.

## Diagnostic removal trials

Both trials keep the scheduler deadline, the foreground task, its cancellation checks and the delivered event. The control awaits the usual background task wrapping the deadline. The experimental caller awaits the scheduler timer directly. Counts below are for the specific timer’s background submissions. The 300-step drag and scroll scene tests passed with both experimental switches enabled. All seven Lab scene tests passed. All 19 existing Kit caret-policy tests passed with the direct timer, including repeated pauses, blur, policy changes, inactivity and restart. The focused fixture compiled the checked-in blink and theme modules against the frozen diagnostic libraries.

| Workload and arm | Operations | Timer-site background submissions | Latency median / p95, ms | Presentation gap p95, ms | Additional evidence |
| --- | ---: | ---: | ---: | ---: | --- |
| Typing, control | 600 | 2,998 | 25.51 / 30.08 | 108.33 | 600 keys shown, final text valid |
| Typing, direct caret timer | 600 | 0 | 26.67 / 34.34 | 108.33 | 600 keys shown, final text valid |
| Focused caret, control | 115 | 230 | 24.908 / 24.961 | 525.00 | 115 visible blinks, 115 distinct preceding callbacks |
| Focused caret, direct timer | 115 | 0 | 24.899 / 24.953 | 525.00 | 115 visible blinks, 115 distinct preceding callbacks |

Typing latency starts at native handler entry and ends at the displayed version’s Metal presentedTime. Blink latency starts at the closest preceding native delayed callback and ends at the blink frame’s Metal presentedTime. Every visible blink mapped to a separate callback, at most 0.957 ms before its CPU draw in the control and 0.553 ms before the draw in the trial. Timing a timer request instead would include the intentional half-second blink delay.

Drag also ran in both orders with the screen position oracle. Each row is one loaded 60-second diagnostic. Within each order both arms used the same frozen binaries. The second order used the final build with preallocated callback records. The outcome at the source was reproducible across the two builds.

| Order and arm | Handled moves | Timer-site background submissions | Input → Metal median / p95, ms | One-refresh share, Metal / screen | Screen step p95 / max, px | Screen frames / failures |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Control first, control | 7,199 | 14,396 | 31.53 / 39.87 | 80.55% / 84.93% | 13.42 / 20.12 | 6,071 / 0 |
| Control first, direct | 7,199 | 0 | 31.57 / 39.79 | 81.12% / 85.55% | 13.42 / 26.83 | 6,065 / 0 |
| Direct first, direct | 7,200 | 0 | 28.43 / 36.68 | 81.06% / 84.04% | 13.42 / 26.83 | 6,050 / 0 |
| Direct first, control | 7,200 | 14,398 | 29.64 / 38.05 | 79.93% / 84.15% | 13.42 / 20.12 | 6,044 / 0 |

All four Metal motion-gap p95s were 16.67 ms. The screen oracle found the dragged card at valid, monotonic input positions in all 24,230 images. The screen’s longest position step rose from three to four input steps in both direct arms. Across the two orders, the count of screen intervals spanning at least three refreshes changed from 0 to 2 and from 3 to 1. The screen observer ran outside the target process.

| Trial capture | Control background, start / end | Direct background, start / end |
| --- | ---: | ---: |
| Typing | 17.36% / 107.98% | 6.89% / 12.55% |
| Focused caret | 5.82% / 80.41% | 21.47% / 15.26% |
| Drag, control first | 1.20% / 27.31% | 13.46% / 20.43% |
| Drag, direct first | 8.72% / 48.79% | 11.84% / 59.44% |

### Classification and proposed ticket

| Scope | Decision | Evidence |
| --- | --- | --- |
| Background waiter for a steadily blinking, focused caret | **AVOIDABLE** | Two fewer background submissions per visible blink. Policy tests, the pixel observer, callback-to-display latency and visible cadence all held. The native timer and foreground update remain needed. |
| Same waiter during typing | **NEEDED** under the retention rule | Direct waiting removed 5.00 background submissions per key at this site. Median latency rose 1.16 ms and p95 rose 4.26 ms in the diagnostic. The trial does not establish latency preservation. |
| Native synthetic-drag waiter | **NEEDED** under the retention rule | Two submissions per move disappeared. Geometry and p95 step size held, but maximum displayed step increased in both orders and the screen one-refresh result was mixed. Smoothness preservation remains unproven. |
| Coalescing deadline and frame-pacing notifications | **NEEDED** pending a targeted equivalence test | The coalescing timer admits pending work and FramePacing calls track actual submitted frames. Submission counts alone give no justified removal. |

**One proposed fix ticket — idle caret timer only.** Add an off-by-default `RUSTUI_P2_IDLE_CARET_TIMER=1` trial for stable focused blink. Preserve the existing timer on edits, focus changes, cursor-policy changes and the typing pause. Expect two fewer background submissions per idle blink, about 230 per minute at the observed cadence. Validate the 19 caret-policy cases, the first key after idle, focus/blur, theme changes and the screen-confirmed blink period. Run the identical-binary A/A control followed by interleaved 20-second off/on blocks. Count submissions per blink and compare process energy/s, CPU/s and instructions/op. Keep screen recording in separate correctness runs. Repeat typing as a guard on the transition out of idle. Use the approved 30%-per-arm ceiling, 5-point balance and eight qualifying blocks out of ten. [Measurement rules](MEASUREMENT_RULES.md)

The unpaired idle diagnostic measured 2.773 versus 2.956 process CPU ms/blink. Avoiding queue entries is demonstrated. A process CPU or energy saving still requires the relative experiment.

## Reproduce

Run these from the checkout root on the test Mac. Each command needs its own fresh output directory. The driver targets only the Lab process it launches. Keep the window focused during the idle and minimal-host captures.

```sh
out="$PWD/target/headstart/p2-4-local"
./scripts/perf/build_p2_cpu.sh "$out/bin" --wakes
export PYTHONPATH=scripts
python3 scripts/perf/run_p24_wakes.py "$out/bin" "$out/primary" typing idle drag bare host
python3 scripts/perf/run_p24_wakes.py "$out/bin" "$out/caret" typing idle --direct-caret-timer
python3 scripts/perf/run_p24_wakes.py "$out/bin" "$out/drag-control" drag --drag-screen
python3 scripts/perf/run_p24_wakes.py "$out/bin" "$out/drag-trial" drag --drag-screen --direct-drag-timer
```

Each run writes the effective configuration, both load samples, process kernel counters, bounded per-caller counts, drawable timing and raw diagnostic output under `target/`. Screen failures identify the affected frame in the observer output.

## Call-site inventory

Raw totals below use the operation and frame denominators from the first table. Offsets identify the calling binary image independently of address randomization. The frozen build’s local symbols and the unabridged per-site names are also written to counts.json after each run. GPUI and native tables observe different levels of the same call path.

<details><summary>GPUI executor call sites</summary>

| Event | Call site | 10k-line editor | Focused caret | Native drag | Bare GPUI quad | Empty RustUI host quad |
| --- | --- | --- | --- | --- | --- | --- |
| foreground | `crates/rustui-gpui-fast-macos/src/window.rs:3702` | 0 | 0 | 14398 | 0 | 0 |
| background | `crates/rustui-gpui-fast-macos/src/window.rs:4692` | 0 | 0 | 14398 | 0 | 0 |
| foreground | `crates/rustui-gpui-fast/src/fast/change_present.rs:329` | 30 | 0 | 11694 | 0 | 0 |
| background | `crates/rustui-gpui-fast/src/fast/change_present.rs:331` | 30 | 0 | 11669 | 0 | 0 |
| foreground | `crates/rustui-gpui-fast/src/fast/immediate_present.rs:571` | 614 | 115 | 7401 | 120 | 120 |
| timer_submit | `crates/rustui-gpui-fast-macos/src/window.rs:4692` | 0 | 0 | 7200 | 0 | 0 |
| timer_submit | `crates/rustui-gpui-fast/src/fast/change_present.rs:331` | 15 | 0 | 5836 | 0 | 0 |
| background | `crates/rustui-gpui-base/src/input/base/blink_cursor.rs:184` | 2998 | 230 | 0 | 0 | 0 |
| foreground | `crates/rustui-gpui-base/src/input/base/blink_cursor.rs:189` | 2100 | 230 | 0 | 0 | 0 |
| timer_submit | `crates/rustui-gpui-base/src/input/base/blink_cursor.rs:184` | 1500 | 115 | 0 | 0 | 0 |
| foreground | `crates/rustui-gpui-component/src/highlighter/input_adapter.rs:97` | 1200 | 0 | 0 | 0 | 0 |
| background | `apps/rustui-lab/src/g0.rs:683` | 1152 | 2 | 0 | 0 | 0 |
| background | `crates/rustui-gpui-fast/src/fast/immediate_present.rs:335` | 599 | 0 | 481 | 0 | 0 |
| background | `crates/rustui-gpui-component/src/highlighter/input_adapter.rs:112` | 600 | 0 | 0 | 0 | 0 |
| foreground | `crates/rustui-gpui-fast-macos/src/window.rs:2907` | 600 | 0 | 0 | 0 | 0 |
| timer_submit | `apps/rustui-lab/src/g0.rs:683` | 576 | 1 | 0 | 0 | 0 |
| foreground | `apps/rustui-lab/src/g0.rs:513` | 576 | 1 | 0 | 0 | 0 |
| foreground | `crates/rustui-gpui-fast/src/fast/immediate_present.rs:327` | 300 | 0 | 241 | 0 | 0 |
| timer_submit | `crates/rustui-gpui-fast/src/fast/immediate_present.rs:335` | 300 | 0 | 241 | 0 | 0 |
| background | `apps/rustui-lab/measurements/p2_minimal.rs:102` | 0 | 0 | 0 | 240 | 240 |
| background | `apps/rustui-lab/src/g0/motion.rs:47` | 0 | 0 | 476 | 0 | 0 |
| foreground | `apps/rustui-lab/measurements/p2_minimal.rs:76` | 0 | 0 | 0 | 121 | 121 |
| timer_submit | `apps/rustui-lab/measurements/p2_minimal.rs:102` | 0 | 0 | 0 | 120 | 120 |
| foreground | `apps/rustui-lab/src/g0/motion.rs:13` | 0 | 0 | 238 | 0 | 0 |
| timer_submit | `apps/rustui-lab/src/g0/motion.rs:47` | 0 | 0 | 238 | 0 | 0 |
| background | `apps/rustui-lab/measurements/p2_minimal.rs:112` | 0 | 0 | 0 | 2 | 2 |
| timer_submit | `apps/rustui-lab/measurements/p2_minimal.rs:112` | 0 | 0 | 0 | 1 | 1 |

</details>

<details><summary>Native call sites</summary>

| Event | Call site | 10k-line editor | Focused caret | Native drag | Bare GPUI quad | Empty RustUI host quad |
| --- | --- | --- | --- | --- | --- | --- |
| dispatch_async_f | `plain+0x181bcc GPUI PlatformScheduler foreground closure` | 5420 | 346 | 33972 | 0 | 0 |
| dispatch_async_f | `plain+0x37e230 AppleDispatcher::dispatch` | 5379 | 232 | 27024 | 0 | 0 |
| dispatch_async | `FramePacing+0x264d8 +[FPCAMetalLayerState _updateLayerState:block:]` | 2400 | 460 | 24615 | 480 | 480 |
| dispatch_async | `FramePacing+0x1c29c FPMTLMetricsDispatchQueueAsync` | 2400 | 460 | 24617 | 478 | 478 |
| dispatch_after_f | `plain+0x37db70 AppleDispatcher::dispatch_after` | 2391 | 116 | 13515 | 0 | 0 |
| dispatch_after_f_fired | `plain+0x37db70 AppleDispatcher::dispatch_after` | 2383 | 116 | 13512 | 0 | 0 |
| dispatch_async_f | `QuartzCore+0x20c948 CA::Context::commit_transaction(CA::Transaction*, double, double*)` | 614 | 0 | 7199 | 0 | 0 |
| dispatch_sync | `LaunchServices+0x7f70 LSSharedMemoryPage::CopyForSessionID(LSSessionID, bool)` | 0 | 0 | 7200 | 0 | 0 |
| dispatch_async_f | `QuartzCore+0x416380 _XImageQueueDidPresent` | 600 | 115 | 6152 | 120 | 120 |
| dispatch_async | `FramePacing+0x1c2f0 FPMTLMetricsNotificationQueueAsync` | 600 | 115 | 6152 | 120 | 120 |
| MTLCommandBuffer.commit | `plain+0x3535ec MetalRenderer` | 600 | 115 | 6155 | 0 | 0 |
| dispatch_sync | `FramePacing+0x2274c _FPGetCurrentAggregationIntervalSeconds` | 120 | 122 | 122 | 122 | 122 |
| dispatch_sync | `SkyLight+0x20e24c copy_primary_conn_send_port` | 600 | 0 | 0 | 0 | 0 |
| dispatch_async_f | `minimal+0x351668 AppleDispatcher::dispatch` | 0 | 0 | 0 | 242 | 242 |
| dispatch_async_f | `minimal+0x15d624 GPUI PlatformScheduler foreground closure` | 0 | 0 | 0 | 241 | 241 |
| dispatch_after_f | `minimal+0x350fa8 AppleDispatcher::dispatch_after` | 0 | 0 | 0 | 121 | 121 |
| dispatch_after_f_fired | `minimal+0x350fa8 AppleDispatcher::dispatch_after` | 0 | 0 | 0 | 121 | 121 |
| MTLCommandBuffer.commit | `minimal+0x326a24 MetalRenderer` | 0 | 0 | 0 | 120 | 120 |
| dispatch_sync | `Metal+0x18d4 MTLCopyAllDevices` | 11 | 11 | 11 | 11 | 11 |
| dispatch_sync | `AGXMetalG13X+0x604d8c void AGX::Texture<(AGXTextureMemoryLayout)3, AGX::G13::Encoders, AGX::G13::Classes>::processCompressedRegion2D<AGX::AppleCompressionGen2::Compressor<(AGX::AppleCompressionGen2::PixelFormat)0, 1u, (unsigned char)1, (AGX::AppleCompressionGen2::SubblockOrder)0, (AGXTextureFootprint)0>, false, (AGXHardwareTextureMemoryOrder)2>(void*, void const*, void*, MTLPixelFormat, unsigned int, unsigned int, unsigned int, unsigned int, unsigned int, unsigned int, unsigned long, unsigned int, unsigned int) const` | 42 | 0 | 0 | 0 | 0 |
| dispatch_sync | `LaunchServices+0x44d4 clientIsAllowedToConnect(__CFDictionary const*)` | 4 | 4 | 0 | 4 | 4 |
| dispatch_sync | `LaunchServices+0x5dc4 LSClientToServerConnection::LSClientToServerConnection(int, __CFDictionary const*)` | 2 | 2 | 0 | 2 | 2 |
| dispatch_sync | `LinkServices+0xacbd8 -[LNWatchdogTimer start]` | 2 | 1 | 1 | 1 | 1 |
| dispatch_async | `AppIntents+0x24ba4 -[LNProcessInstanceRegistryClient _handleInterruptionForConnectionGeneration:]` | 2 | 1 | 1 | 1 | 1 |
| dispatch_sync | `LinkServices+0xacd68 -[LNWatchdogTimer cancelIfNotAlreadyCanceled]` | 2 | 1 | 1 | 1 | 1 |
| dispatch_async | `CoreFoundation+0x46dd8 __CFRunLoopSetOptionsReason` | 1 | 1 | 1 | 1 | 1 |
| dispatch_async | `libsystem_notify.dylib+0x5b58 notify_monitor_file` | 1 | 0 | 0 | 0 | 0 |
| dispatch_sync | `InputAnalytics+0x13354 +[IAXPCSPIObject xpcClient]` | 1 | 0 | 0 | 0 | 0 |
| dispatch_sync | `CoreAnalytics+0xa618 CoreAnalytics::Client::sendXpcMessage(applesauce::xpc::dict const&, XPCMessagePriority, bool, bool, bool)` | 1 | 0 | 0 | 0 | 0 |
| dispatch_async | `CoreAnalytics+0xb8e0 CoreAnalytics::Client::sendXpcMessage_sync(applesauce::xpc::dict, XPCMessagePriority, bool, bool, bool)` | 1 | 0 | 0 | 0 | 0 |
| dispatch_sync | `CoreAnalytics+0xbb60 ___ZN13CoreAnalytics6Client19sendXpcMessage_syncEN10applesauce3xpc4dictE18XPCMessagePrioritybbb_block_invoke` | 1 | 0 | 0 | 0 | 0 |
| dispatch_async | `UniformTypeIdentifiers+0x62bc +[UTType _typeWithTypeRecord:detachTypeRecord:findConstant:installInConstant:]` | 1 | 0 | 0 | 0 | 0 |
| dispatch_sync | `CoreAnalytics+0xc428 ___ZN13CoreAnalytics6Client26retryXpcMessageHelper_syncEN10applesauce3xpc4dictE18XPCMessagePrioritybhy_block_invoke` | 1 | 0 | 0 | 0 | 0 |
| dispatch_after | `AppIntents+0x24d4c __78-[LNProcessInstanceRegistryClient _handleInterruptionForConnectionGeneration:]_block_invoke` | 1 | 0 | 0 | 0 | 0 |

</details>
