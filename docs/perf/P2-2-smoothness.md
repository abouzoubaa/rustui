# P2-2 — Drag and scroll smoothness

The moving rectangle stayed visible, matched a native input position, and advanced in order throughout the measured drag runs. The scrolling rows advanced in order as well. There were **zero pixel-check failures in 75,580 complete window images** across RustUI and the AppKit reference. There are two measurable contributors to uneven motion: the posted driver delivers at irregular intervals, and RustUI's per-surface frame coalescing adds unevenness even with regular input.

## Screen cadence

Each row covers one 60-second native Cocoa run on an M1 Max, macOS 27.3 (26C5047e), 1200 × 800 pt at 2× on the built-in ProMotion display. RustUI used the G5 profile, display sync on, damage off and buffered logs. All captures qualified under the profiling rule and were labeled **loaded**. Results describe individual diagnostic runs.

“Images” includes repeated positions in complete ScreenCaptureKit buffers. “Changes” counts distinct successive positions. The two percentage columns give the share at **one / two / three or more nominal refreshes**, rounded to the nearest 8.333 ms using the screen's 120 Hz maximum. ProMotion can vary the interval. These bins describe observed window-update spacing, not an independent count of physical scanouts. ScreenCaptureKit delivered idle notifications separately; without a new complete buffer there are no fresh pixels to inspect.

| App and motion | Driver | GPUI coalescing | Images | Changes | All image intervals, % 1 / 2 / 3+ | Changed-position intervals, % 1 / 2 / 3+ | Changed interval ms, median / p95 |
|---|---|---|---:|---:|---:|---:|---:|
| RustUI drag | posted | on | 6,073 | 5,998 | 86.58 / 13.41 / 0.02 | 85.18 / 14.81 / 0.02 | 9.25 / 14.88 |
| RustUI drag | posted | off | 6,185 | 6,118 | 88.94 / 11.06 / 0.00 | 87.76 / 12.24 / 0.00 | 9.15 / 14.39 |
| AppKit drag | posted | — | 5,686 | 4,840 | 75.69 / 24.31 / 0.00 | 56.15 / 41.52 / 2.34 | 10.04 / 19.46 |
| RustUI drag | regular | on | 6,165 | 6,088 | 88.72 / 11.28 / 0.00 | 87.35 / 12.62 / 0.03 | 9.14 / 14.69 |
| RustUI drag | regular | off | 6,628 | 6,626 | 99.59 / 0.41 / 0.00 | 99.58 / 0.42 / 0.00 | 8.94 / 10.40 |
| AppKit drag | regular | — | 6,315 | 6,304 | 91.37 / 8.62 / 0.02 | 91.23 / 8.71 / 0.06 | 9.08 / 13.65 |
| RustUI scroll | posted | on | 6,219 | 6,091 | 88.73 / 11.26 / 0.02 | 86.54 / 13.42 / 0.05 | 9.05 / 15.26 |
| RustUI scroll | posted | off | 6,329 | 6,218 | 90.80 / 9.18 / 0.02 | 88.95 / 11.05 / 0.00 | 8.98 / 14.38 |
| AppKit scroll | posted | — | 6,057 | 5,465 | 84.73 / 15.22 / 0.05 | 73.26 / 25.82 / 0.92 | 9.15 / 18.52 |
| RustUI scroll | regular | on | 6,535 | 6,474 | 96.50 / 3.49 / 0.02 | 95.61 / 4.39 / 0.00 | 8.87 / 12.16 |
| RustUI scroll | regular | off | 6,872 | 6,866 | 99.84 / 0.15 / 0.01 | 99.85 / 0.15 / 0.00 | 8.52 / 9.70 |
| AppKit scroll | regular | — | 6,516 | 6,462 | 96.01 / 3.98 / 0.02 | 95.31 / 4.61 / 0.08 | 8.97 / 12.37 |

## Position and input timing

One native scroll post moves one point (two device pixels). A normal drag step is three points horizontally and 1.5 points vertically (6.71 device pixels along the path). A two-point lane change at each reversal gives every position a unique input index. “Multi-step” counts adjacent complete images whose indices advance by two or more inputs. The screen step percentiles include repeated positions. The last column counts pre-build deferral records; multiple attempts can precede one displayed change.

| App and motion | Driver | GPUI coalescing | Native posts / callbacks | Posting interval ms, median / p95 | Native callback interval ms, median / p95 | Input steps per callback, median / p95 | Screen step px, median / p95 | Repeated / multi-step images | Build deferrals |
|---|---|---|---:|---:|---:|---:|---:|---:|---:|
| RustUI drag | posted | on | 6,164 / 6,164 | 9.77 / 10.44 | 9.66 / 11.23 | 1.00 / 1.00 | 6.71 / 6.71 | 74 / 163 | 1,396 |
| RustUI drag | posted | off | 6,176 / 6,175 | 9.77 / 10.38 | 9.65 / 11.21 | 1.00 / 1.00 | 6.71 / 6.71 | 66 / 56 | 0 |
| AppKit drag | posted | — | 5,670 / 5,669 | 10.65 / 11.70 | 10.68 / 12.10 | 1.00 / 1.00 | 6.71 / 13.42 | 845 / 829 | — |
| RustUI drag | regular | on | 7,200 / 7,200 | 8.33 / 8.58 | 8.33 / 8.77 | 1.00 / 1.00 | 6.71 / 13.42 | 76 / 1,066 | 6,207 |
| RustUI drag | regular | off | 7,200 / 7,200 | 8.33 / 8.58 | 8.33 / 8.67 | 1.00 / 1.00 | 6.71 / 13.42 | 1 / 572 | 0 |
| AppKit drag | regular | — | 7,200 / 7,200 | 8.33 / 8.59 | 8.33 / 8.71 | 1.00 / 1.00 | 6.71 / 13.42 | 10 / 895 | — |
| RustUI scroll | posted | on | 6,294 / 6,293 | 9.59 / 9.96 | 9.26 / 12.46 | 1.00 / 1.00 | 2.00 / 2.00 | 127 / 201 | 4,071 |
| RustUI scroll | posted | off | 6,295 / 6,294 | 9.59 / 9.93 | 9.23 / 12.38 | 1.00 / 1.00 | 2.00 / 2.00 | 110 / 75 | 0 |
| AppKit scroll | posted | — | 6,343 / 6,335 | 9.61 / 9.70 | 9.20 / 12.94 | 1.00 / 1.00 | 2.00 / 4.00 | 591 / 868 | — |
| RustUI scroll | regular | on | 7,200 / 7,194 | 8.33 / 8.33 | 8.33 / 8.64 | 1.00 / 1.00 | 2.00 / 4.00 | 60 / 716 | 6,030 |
| RustUI scroll | regular | off | 7,200 / 7,194 | 8.33 / 8.33 | 8.33 / 8.37 | 1.00 / 1.00 | 2.00 / 2.00 | 5 / 327 | 0 |
| AppKit scroll | regular | — | 7,200 / 7,146 | 8.33 / 8.33 | 8.33 / 9.52 | 1.00 / 1.00 | 2.00 / 4.00 | 53 / 732 | — |

### What explains the uneven movement?

- **The input driver matters in both applications.** With G5 coalescing off, changing from the relative posted driver to the absolute 120 Hz driver increased single-refresh changes from **87.76% to 99.58%** for RustUI drag and **88.95% to 99.85%** for RustUI scroll. The same driver change moved AppKit drag from **56.15% to 91.23%** and scroll from **73.26% to 95.31%**. The relative driver schedules its next event after the current wake. The absolute driver schedules 7,200 deadlines exactly 1/120 s apart; macOS can still delay the post or combine wheel events. The tables give the actual delivery intervals.
- **RustUI coalescing contributes independently.** With the regular driver, both RustUI drag runs handled all 7,200 events. Callback p95 was **8.77 ms on / 8.67 ms off**, but one-refresh motion fell from **99.58% off to 87.35% on** (12.23 percentage points). The on arm logged **6,207** deferred builds and 76 repeated complete images, versus zero deferred builds and one repeat off. Regular scroll handled 7,194 native callbacks in both runs; its one-refresh share fell from **99.85% off to 95.61% on** (4.24 points). Deferrals rose from zero to 6,030. These counts measure scheduler decisions, not the number of missed refreshes.
- **Regular timing does not guarantee uniform distance.** In regular drag the p95 screen displacement was **13.42 px** with either coalescing setting, twice the usual input step. Showing the newest input can advance two positions between images even when their timestamps fall in the one-refresh bin. In regular scroll the p95 displacement changed from **4 px on to 2 px off**. The experiment establishes both contributors under these conditions. Their exact shares on an end user's physical mouse or trackpad remain unmeasured.

### One proposed fix ticket

Test refresh-aligned, per-surface frame admission under **`GPUI_FAST_REFRESH_SLOT_COALESCE=1`**, default off. In `crates/rustui-gpui-fast/src/fast/change_present.rs`, `Surface::before_build` derives its deadline from the previous build or submit time plus one period. When an input arrives just ahead of that rolling deadline, `arm` schedules a timer. Test using the display refresh phase to identify each surface's next eligible slot and consume its latest pending version once. Keep the existing order, drawable-capacity and stale-version guards. A build deferral can be correct; the hypothesis is that deferrals spanning an available refresh explain part of the drag result.

Test with deterministic early/on-time/late inputs across refresh boundaries and independent overlay surfaces. Require no duplicate submission for a version, exact final positions, the 300-step scene tests and the screen oracle. Then use five matched alternating switch-off/on pairs per affected workload under the **10% background CPU limit**, with both event drivers. Compare spacing and displacement, native input-to-display latency, build counts and process CPU. The 12.23-point drag gap is the motivation for the trial. It is not an expected shipping gain.

## Safety checks and controls

- **Scene level.** `scripts/check.sh` runs the Lab library tests. Each dispatches 300 native-equivalent GPUI inputs to the mounted G0 component, builds the scene, and inspects its painted quads. The drag test checks the moving card's exact origin, forward progress and draw order while the rectangles overlap. The scroll test decodes visible row identities and verifies their exact expected position after every wheel input. Failures include the frame index and positions.
- **Screen level.** A separate nonactivating ScreenCaptureKit process captures the target window by process and window ID. It calibrates the initial blue 200 × 120 pt card or the initial boundaries of color-coded, 24 pt scroll rows. On each complete image it checks geometry, decodes the input index, verifies that this native sample had been posted by the SCK display timestamp, and checks forward progress on the scripted path. A held position is allowed. The observer writes `failure-<displayTime>.png` for every failing image under the capture directory. **Failing frames / PNGs in the measured windows: none.** SCK's window capture cannot certify unseen display scanouts.
- **AppKit.** The reference moves an actual `NSView` through `mouseDragged:` and scrolls an `NSScrollView` with native wheel input. It uses the same window, item dimensions, wheel deltas, trajectory, and absolute driver as RustUI. For the relative posted arm each app uses its own main-loop wake after a relative background timer. GPUI coalescing applies only to RustUI. For wheel motion, a posted sample and its delivered callback may differ because of event combining and AppKit's asynchronous scrolling. The screen oracle uses the cumulative native post ledger for both apps.
- **Switch isolation.** The reversible candidate `gpui-fast-p2-motion-control-v1-fast` adds a build-time gate to GPUI Fast. The capture build script selects it with `RUSTUI_P2_BUILD_MOTION_CONTROL=1` and builds the Lab with its `p2-motion-diagnostics` Cargo feature. Only in that diagnostic Fast build can `RUSTUI_P2_DISABLE_COALESCE=1` disable the shipping coalescer. Each RustUI capture checked its effective profile, coalescing state and viewport at startup. Both GPUI Fast stacks reference the same hashed candidate. No product default or scheduling fix was changed.

## Realistic typing

`rustui-lab --p2-typing` types the fixed 2,000-character Rust source in `apps/rustui-lab/measurements/typing_2000.rs`, in word order, into the real CodeEditor. Each native key is issued at 10 keys/s. Roughly every 40 keys the script mistypes a letter, enters the next letter, moves back and corrects the typo with Backspace. This preserves the surrounding text during correction. The workload records exact editor text after every accepted edit and checks the final text against the source.

| Native keys | Backspace corrections | Accepted text edits | Edits restoring a prior state | Final source | Duration |
|---:|---:|---:|---:|---|---:|
| 2,220 | 55 | 2,110 | **0 (0%)** | Exact match, all 2,000 characters | 222.003 s |

The remaining 110 keys moved the caret. This run validates the workload. It does not time a highlighting optimization.

## Machine load

Background CPU is in percent of one core. Each arm had a 60-second first-launch settling period and 10-second samples before and after capture. WindowServer, kernel_task, Lab, runner and Codex were excluded according to the repository's profiling rule. All start/end thermal readings reported no thermal or performance warning. All twelve runs stayed below the 200% diagnostic ceiling; the 10% rule still applies to future paired optimization benchmarks.

| App and motion | Driver | GPUI coalescing | Background start / end % | Label | Top five at start, % of one core | Top five at end, % of one core |
|---|---|---|---:|---|---|---|
| RustUI drag | posted | on | 44.1 / 32.1 | loaded | bird 14.0%, cloudd 5.7%, fileproviderd 4.6%, WidgetRenderer_Activities 3.1%, nsurlsessiond 1.5% | WidgetRenderer_Activities 4.6%, NotificationCenter 4.1%, PerfPowerServices 2.7%, MenuBarAgent 1.8%, AXVisualSupportAgent 1.5% |
| RustUI drag | posted | off | 9.6 / 27.2 | loaded | WidgetRenderer_Activities 3.6%, com.apple.DriverKit-AppleBCMWLAN 0.8%, AXVisualSupportAgent 0.7%, clocksyncd 0.6%, ControlCenter 0.6% | WidgetRenderer_Activities 4.7%, cloudd 4.5%, PerfPowerServices 2.2%, MenuBarAgent 1.6%, AXVisualSupportAgent 1.6% |
| AppKit drag | posted | — | 18.0 / 33.3 | loaded | cloudd 4.2%, WidgetRenderer_Activities 3.2%, launchd 2.5%, com.apple.DriverKit-AppleBCMWLAN 0.9%, AXVisualSupportAgent 0.8% | WidgetRenderer_Activities 4.8%, PerfPowerServices 2.0%, AXVisualSupportAgent 1.7%, MenuBarAgent 1.6%, corebrightnessd 1.5% |
| RustUI drag | regular | on | 13.7 / 33.8 | loaded | WidgetRenderer_Activities 3.4%, launchd 3.4%, AXVisualSupportAgent 0.9%, com.apple.DriverKit-AppleBCMWLAN 0.7%, ControlCenter 0.6% | WidgetRenderer_Activities 4.7%, sysmond 2.5%, MenuBarAgent 1.7%, PerfPowerServices 1.7%, AXVisualSupportAgent 1.6% |
| RustUI drag | regular | off | 16.8 / 29.0 | loaded | cloudd 4.1%, WidgetRenderer_Activities 3.1%, launchd 1.3%, com.apple.DriverKit-AppleBCMWLAN 0.9%, AXVisualSupportAgent 0.8% | WidgetRenderer_Activities 4.8%, cloudd 4.6%, PerfPowerServices 1.9%, MenuBarAgent 1.8%, AXVisualSupportAgent 1.5% |
| AppKit drag | regular | — | 17.7 / 67.4 | loaded | cloudd 4.5%, WidgetRenderer_Activities 3.5%, com.apple.DriverKit-AppleBCMWLAN 1.5%, nsurlsessiond 1.0%, AXVisualSupportAgent 0.8% | routined 23.1%, WidgetRenderer_Activities 4.7%, PerfPowerServices 1.9%, MenuBarAgent 1.5%, AXVisualSupportAgent 1.5% |
| RustUI scroll | posted | on | 11.1 / 74.7 | loaded | WidgetRenderer_Activities 3.4%, wifianalyticsd 1.3%, com.apple.DriverKit-AppleBCMWLAN 0.9%, AXVisualSupportAgent 0.8%, airportd 0.7% | duetexpertd 42.1%, WidgetRenderer_Activities 4.8%, launchd 2.3%, PerfPowerServices 1.7%, MenuBarAgent 1.6% |
| RustUI scroll | posted | off | 10.4 / 61.4 | loaded | WidgetRenderer_Activities 3.3%, AXVisualSupportAgent 0.7%, cloudd 0.7%, fileproviderd 0.6%, com.apple.DriverKit-AppleBCMWLAN 0.6% | bird 14.3%, fileproviderd 7.4%, cloudd 4.6%, WidgetRenderer_Activities 4.6%, launchd 3.4% |
| AppKit scroll | posted | — | 20.0 / 33.2 | loaded | WidgetRenderer_Activities 3.4%, com.apple.DriverKit-AppleBCMWLAN 0.9%, AXVisualSupportAgent 0.8%, ControlCenter 0.6%, airportd 0.6% | WidgetRenderer_Activities 4.7%, PerfPowerServices 2.0%, MenuBarAgent 1.8%, launchd 1.7%, AXVisualSupportAgent 1.6% |
| RustUI scroll | regular | on | 8.5 / 34.8 | loaded | WidgetRenderer_Activities 3.3%, AXVisualSupportAgent 0.7%, com.apple.DriverKit-AppleBCMWLAN 0.6%, ControlCenter 0.6%, clocksyncd 0.5% | WidgetRenderer_Activities 4.8%, MenuBarAgent 1.8%, PerfPowerServices 1.7%, AXVisualSupportAgent 1.5%, corebrightnessd 1.5% |
| RustUI scroll | regular | off | 16.8 / 28.9 | loaded | cloudd 4.2%, WidgetRenderer_Activities 3.2%, launchd 2.6%, nsurlsessiond 0.8%, com.apple.DriverKit-AppleBCMWLAN 0.8% | WidgetRenderer_Activities 4.8%, MenuBarAgent 1.7%, PerfPowerServices 1.7%, corebrightnessd 1.5%, AXVisualSupportAgent 1.4% |
| AppKit scroll | regular | — | 13.4 / 30.4 | loaded | launchd 3.9%, WidgetRenderer_Activities 3.5%, AXVisualSupportAgent 0.8%, com.apple.DriverKit-AppleBCMWLAN 0.6%, ControlCenter 0.5% | WidgetRenderer_Activities 5.1%, PerfPowerServices 1.8%, AXVisualSupportAgent 1.5%, MenuBarAgent 1.5%, corebrightnessd 1.4% |

## Confirmation on the final diagnostic build

The initial 12-arm matrix used the same switch body packaged as a GPUI Cargo feature. That packaging conflicted with historical source-verification fixtures. The submitted candidate selects the body at build time without modifying the GPUI package manifest. Four additional 60-second captures on that binary repeated the regular-input RustUI comparisons. All four had zero pixel failures (26,240 images), bringing the total across both series to **101,820 checked images**. The final build reproduced longer gaps with coalescing enabled in both workloads.

| Scene | Coalescing | Images | Changed intervals % 1 / 2 / 3+ | Native callback p95 ms | Motion p95 ms | Repeats | Build deferrals | Background start / end % |
|---|---|---:|---:|---:|---:|---:|---:|---:|
| drag | on | 6,162 | 88.19 / 11.77 / 0.03 | 8.56 | 14.72 | 79 | 6,065 | 13.3 / 34.0 |
| drag | off | 6,622 | 99.44 / 0.56 / 0.00 | 8.68 | 10.48 | 1 | 0 | 9.5 / 39.2 |
| scroll | on | 6,581 | 90.84 / 9.11 / 0.05 | 8.59 | 14.12 | 73 | 6,007 | 14.1 / 34.9 |
| scroll | off | 6,875 | 99.88 / 0.12 / 0.00 | 8.37 | 9.73 | 4 | 0 | 15.1 / 140.2 |

All four confirmations were labeled **loaded** under the profiling rule. No thermal or performance warning was reported. Background processes at the measurement boundaries were as follows.

| Scene | Coalescing | Top five at start | Top five at end |
|---|---|---|---|
| drag | on | WidgetRenderer_Activities 3.5%, com.apple.DriverKit-AppleBCMWLAN 1.2%, ControlCenter 0.6%, AXVisualSupportAgent 0.6%, securityd 0.4% | WidgetRenderer_Activities 5.2%, launchd 2.8%, PerfPowerServices 1.6%, MenuBarAgent 1.6%, AXVisualSupportAgent 1.5% |
| drag | off | WidgetRenderer_Activities 3.6%, com.apple.DriverKit-AppleBCMWLAN 0.8%, ControlCenter 0.6%, AXVisualSupportAgent 0.6%, clocksyncd 0.4% | WidgetRenderer_Activities 5.1%, cloudd 4.4%, launchd 3.0%, PerfPowerServices 1.9%, MenuBarAgent 1.7% |
| scroll | on | cloudd 4.3%, WidgetRenderer_Activities 3.5%, AXVisualSupportAgent 0.7%, nsurlsessiond 0.7%, com.apple.DriverKit-AppleBCMWLAN 0.6% | WidgetRenderer_Activities 5.1%, PerfPowerServices 1.8%, MenuBarAgent 1.7%, AXVisualSupportAgent 1.4%, corebrightnessd 1.4% |
| scroll | off | WidgetRenderer_Activities 3.6%, launchd 3.1%, com.apple.DriverKit-AppleBCMWLAN 0.9%, wifianalyticsd 0.9%, airportd 0.8% | mds_stores 31.7%, mds 28.3%, duetexpertd 27.6%, mdsync 18.6%, WidgetRenderer_Activities 4.7% |

## Reproduction

Run from the repository root on a Mac with ScreenCaptureKit recording access. The build script freezes a release Lab executable, the AppKit control, the native event helper, and the pixel observer. A full run stores each arm's input ledger, screen observations, exact environment and result under the chosen output directory. Startup and calibration are outside the measured 60 seconds.

```sh
./scripts/perf/build_p2_motion.sh target/headstart/p2-2
RUSTUI_L1_NATIVE=1 RUSTUI_G5_PROFILE=1 RUSTUI_DAMAGE=0 GPUI_FAST_NO_DISPLAY_SYNC=0 RUSTUI_FRAME_LOG=buffered target/headstart/p2-2/lab --p2-typing
python3 scripts/perf/run_p2_motion.py target/headstart/p2-2 target/headstart/p2-2/fresh-runs
```
