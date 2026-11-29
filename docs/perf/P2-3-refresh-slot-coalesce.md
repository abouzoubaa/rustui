# P2-3 — Drag and scroll at display refresh boundaries

The candidate is `GPUI_FAST_REFRESH_SLOT_COALESCE=1`. A uses shipping coalescing, B enables the candidate, and C disables coalescing through the diagnostic-only motion control. All three use the G5 profile, synchronized display, damage off and buffered logging.

**Decision: keep the candidate opt-in.** The screen oracle passed. None of the four workloads supplied a qualified A/B pair in the ticket timebox. The synchronized, regular-input functional run showed one-refresh motion on 663/663 drag intervals and 679/680 scroll intervals over six seconds. Five adjacent pairs are still needed to establish sustained cadence, latency and CPU.

## Scheduling

The previous scheduler delays a second submission until one period after the previous build or submission. A build just before a refresh can therefore exclude a fresh input just after it. B takes a display edge as its phase origin and computes the first slot boundary strictly after that surface's previous admission. A single existing timer wakes the window at the earliest pending surface boundary and builds from the latest input state. Each surface keeps its own build, submission and pending-version state. A stale or superseded submission cannot cancel a newer pending version. The renderer still checks drawable capacity and presentation order.

On macOS 14 and later, the Metal display link supplies its target presentation time. While immediate input has detached that link, a synchronized drawable's presented handler supplies an observed display edge. Both use the QuartzCore host clock. Moving the window to another screen invalidates the phase and outstanding old-screen observations. With no fresh observation the scheduler uses its previous rolling interval. Selecting the older display-link path logs `unsupported` and keeps that interval.

## Method

The release Lab and its native helper are identical across arms. Each capture drives either a rectangle over a second rectangle or a scrolling list in a 1200 × 800 pt window at 2×. The regular driver schedules native events against absolute 120 Hz deadlines. The posted driver waits a period after posting each event. The screen observer decodes physical positions from complete ScreenCaptureKit images and checks them against the native input ledger. It saves a PNG for a missing, unmatched or backward position.

The one-refresh share uses intervals between changes of the displayed position. Motion p95 uses those same intervals. Input-to-display latency joins the native posting timestamp of the visible position to its first ScreenCaptureKit display time. Builds are counted at CPU draw entry. Process CPU includes user and system time from all Lab threads, including the native event driver. The P verdict uses CPU per attempted present. Screen-step p95 includes unchanged complete images, whose step is zero. CPU seconds per second are also reported because scheduling can change the number of attempts.

The runner checks thermal status and measures background CPU before each comparison arm and over its timed window. It excludes the Lab, its runner and screen sampler, Codex and its agents, WindowServer and kernel_task. The last two are reported separately. The ceiling is 10% of one core. A workload needs five qualified adjacent A/B pairs, alternating order. Each pair has a 20-minute quiet wait and at most three retries. C is a standalone reference and does not enter the verdict.

## Reproduction

```sh
out=target/headstart/p2-3
./scripts/perf/build_p2_motion.sh "$out/bin"
python3 scripts/perf/run_p2_refresh_slots.py "$out/bin" "$out/captures" functional
python3 scripts/perf/run_p2_refresh_slots.py "$out/bin" "$out/captures" reference
python3 scripts/perf/run_p2_refresh_slots.py "$out/bin" "$out/captures" pairs
```


## Qualified adjacent pairs

| Workload and arm | Captures | One refresh % | Motion p95 ms | Step p95 px | Input→SCK median ms | Input→SCK p95 ms | Builds/s | CPU s/s | CPU ms/attempt | P verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| drag-regular A | 0 | — | — | — | — | — | — | — | — | control |
| drag-regular B | 0 | — | — | — | — | — | — | — | — | INCONCLUSIVE |
| scroll-regular A | 0 | — | — | — | — | — | — | — | — | control |
| scroll-regular B | 0 | — | — | — | — | — | — | — | — | INCONCLUSIVE |
| drag-posted A | 0 | — | — | — | — | — | — | — | — | control |
| drag-posted B | 0 | — | — | — | — | — | — | — | — | INCONCLUSIVE |
| scroll-posted A | 0 | — | — | — | — | — | — | — | — | control |
| scroll-posted B | 0 | — | — | — | — | — | — | — | — | INCONCLUSIVE |

## Coalescing disabled — reference only

| Workload and arm | Captures | One refresh % | Motion p95 ms | Step p95 px | Input→SCK median ms | Input→SCK p95 ms | Builds/s | CPU s/s | CPU ms/attempt | P verdict |
|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|---|
| drag-posted C | 1 | 87.868 | 14.357 | 6.708 | 15.223 | 19.302 | 103.167 | 0.259 | 2.506 | reference |
| drag-regular C | 1 | 99.700 | 10.214 | 13.416 | 19.427 | 22.158 | 119.817 | 0.327 | 2.729 | reference |
| scroll-posted C | 1 | 89.128 | 14.226 | 2.000 | 14.945 | 20.100 | 104.900 | 0.237 | 2.255 | reference |
| scroll-regular C | 1 | 99.926 | 9.850 | 4.000 | 24.190 | 26.602 | 119.917 | 0.263 | 2.193 | reference |

## Screen and legacy checks

| Workload / arm | Checked images | Visible changes | Phase observed | Failed images |
|---|---:|---:|---|---:|
| functional-drag-posted-B | 619 | 608 | True | 0 |
| functional-drag-regular-B | 665 | 664 | True | 0 |
| functional-drag-regular-legacy | 625 | 621 | False | 0 |
| functional-scroll-posted-B | 624 | 616 | True | 0 |
| functional-scroll-regular-B | 683 | 681 | True | 0 |
| reference-drag-posted-C | 6188 | 6150 | False | 0 |
| reference-drag-regular-C | 6672 | 6671 | False | 0 |
| reference-scroll-posted-C | 6308 | 6219 | False | 0 |
| reference-scroll-regular-C | 6732 | 6731 | False | 0 |

## Load and exclusions

All percentages in this section use one core. The preflight row shows the last valid sample for each attempted pair, including a control if attempted.

| Pair | Valid preflights | Range % | Last % | WindowServer % | kernel_task % | Last top five background processes (% CPU) |
|---|---:|---:|---:|---:|---:|---|
| drag-posted-pair1 | 23 | 9.2–43.3 | 16.0 | 14.8 | 9.6 | cloudd 4.6%, WidgetRenderer_Activities 3.4%, nsurlsessiond 1.0%, dasd 0.7%, AXVisualSupportAgent 0.7% |
| drag-regular-pair1 | 13 | 2.2–76.7 | 9.3 | 17.9 | 9.5 | WidgetRenderer_Activities 3.4%, com.apple.DriverKit-AppleBCMWLAN 0.9%, wifianalyticsd 0.8%, AXVisualSupportAgent 0.6%, ControlCenter 0.5% |
| drag-regular-pair2 | 23 | 7.9–62.6 | 8.7 | 14.3 | 9.6 | WidgetRenderer_Activities 3.5%, com.apple.DriverKit-AppleBCMWLAN 0.8%, AXVisualSupportAgent 0.7%, ControlCenter 0.6%, clocksyncd 0.5% |
| scroll-posted-pair1 | 15 | 7.6–91.5 | 8.0 | 14.7 | 9.6 | WidgetRenderer_Activities 3.6%, AXVisualSupportAgent 0.7%, com.apple.DriverKit-AppleBCMWLAN 0.7%, airportd 0.6%, ControlCenter 0.5% |
| scroll-regular-pair1 | 22 | 1.8–62.4 | 10.0 | 18.6 | 9.6 | WidgetRenderer_Activities 3.5%, com.apple.DriverKit-AppleBCMWLAN 0.7%, AXVisualSupportAgent 0.7%, ControlCenter 0.6%, dasd 0.5% |
| scroll-regular-pair2 | 2 | 8.5–36.4 | 8.5 | 13.9 | 9.5 | WidgetRenderer_Activities 3.4%, AXVisualSupportAgent 0.7%, com.apple.DriverKit-AppleBCMWLAN 0.7%, ControlCenter 0.5%, airportd 0.5% |

| Timed arm | Background % | WindowServer % | kernel_task % |
|---|---:|---:|---:|
| drag-posted-pair1/try1/X | 48.98 | 53.63 | 19.88 |
| drag-posted-pair1/try2/X | 40.68 | 53.81 | 19.87 |
| drag-posted-pair1/try3/X | 44.98 | 53.54 | 19.87 |
| drag-regular-pair1/try1/X | 28.79 | 50.99 | 19.87 |
| drag-regular-pair1/try2/X | 32.25 | 52.91 | 21.52 |
| drag-regular-pair1/try3/X | 24.88 | 53.21 | 21.52 |
| drag-regular-pair1/try4/X | 30.09 | 52.92 | 19.87 |
| drag-regular-pair2/try1/X | 28.48 | 52.53 | 21.52 |
| drag-regular-pair2/try2/X | 44.94 | 52.98 | 21.52 |
| drag-regular-pair2/try3/X | 29.01 | 53.18 | 19.87 |
| drag-regular-pair2/try4/X | 47.27 | 53.14 | 21.52 |
| reference-drag-posted-C | 28.69 | 51.64 | 19.87 |
| reference-drag-regular-C | 76.06 | 50.97 | 23.18 |
| reference-scroll-posted-C | 40.94 | 48.20 | 18.22 |
| reference-scroll-regular-C | 114.35 | 46.05 | 21.52 |
| scroll-posted-pair1/try1/X | 29.44 | 48.42 | 18.21 |
| scroll-posted-pair1/try2/X | 32.22 | 48.65 | 18.21 |
| scroll-posted-pair1/try3/X | 34.43 | 48.46 | 18.22 |
| scroll-posted-pair1/try4/X | 50.55 | 48.26 | 18.21 |
| scroll-regular-pair1/try1/X | 58.82 | 48.02 | 21.53 |
| scroll-regular-pair1/try2/X | 59.05 | 46.40 | 19.87 |
| scroll-regular-pair1/try3/X | 34.38 | 48.81 | 21.53 |
| scroll-regular-pair1/try4/X | 57.49 | 45.96 | 19.87 |
| scroll-regular-pair2/try1/X | 32.19 | 46.76 | 18.22 |

### Why the controls could not qualify

The runner began with the identical-binary A/A control. X in the timed-arm table denotes its first, baseline arm. Twenty X captures started after the background check passed. Every one exceeded 10% during the measured 60 seconds (24.88–59.05%). The second control arm and the matched A/B comparisons therefore do not have results. There were no valid paired percentage changes to summarize. The C references exceeded the ceiling too and are descriptive only. The independent six-second B checks demonstrate correct frame contents and phase observation.

The following are the five highest background processes **during the lowest-load timed control** for each workload, ranked by CPU. The separate preflight table above shows why passing the start check alone was insufficient.

| Workload | Timed background | Five largest processes (% of one core) |
|---|---:|---|
| drag, regular | 24.88% | replayd 5.04%, WidgetRenderer_Activities 4.50%, cloudd 2.77%, fileproviderd 1.22%, launchd 1.18% |
| scroll, regular | 32.19% | AXVisualSupportAgent 7.29%, replayd 4.44%, WidgetRenderer_Activities 3.79%, launchd 3.65%, cloudd 1.58% |
| drag, posted | 40.68% | replayd 5.24%, WidgetRenderer_Activities 4.59%, airportd 3.55%, cloudd 2.97%, bird 2.85% |
| scroll, posted | 29.44% | AXVisualSupportAgent 6.75%, replayd 4.47%, launchd 3.95%, WidgetRenderer_Activities 3.87%, launchservicesd 1.15% |

## Validation

Both 300-step production-scene checks passed, including exact positions and movement direction. The deterministic scheduler tests exercised early, on-time and late arrivals, queued versions superseding earlier versions, a build crossing a slot boundary, and independent overlay submissions. The forced legacy capture took the rolling path and emitted the unsupported diagnostic. The observer checked 2,591 candidate images, 625 forced-legacy images and 25,900 reference images with zero failures.

The repository check passed: 1,878 passed, 7 ignored, 0 failed. Candidate-mode source verification, exact reversal and replay of the latency and damage stacks, and all nine native Metal proofs passed. The standalone state-machine fixture also ran its configuration-specific tests. The production profile and its default coalescing policy are unchanged.
