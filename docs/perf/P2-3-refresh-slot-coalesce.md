# P2-3 — Drag and scroll at display refresh boundaries

The [P2-3b load study](#p2-3b--isolate-screen-recording-from-the-cpu-comparison) below records the owner-directed follow-up.

The candidate is `GPUI_FAST_REFRESH_SLOT_COALESCE=1`. A uses shipping coalescing, B enables the candidate, and C disables coalescing through the diagnostic-only motion control. All three use the G5 profile, synchronized display, damage off and buffered logging.

**Decision: keep the candidate opt-in.** The identical-binary control missed the instruction repeatability gate. Drag and scroll have no qualifying candidate comparison.

## Retired instructions per operation, 29 November 2026

**A/A INCONCLUSIVE.** Five of ten regular-drag slots qualified on load. Only one of the five was within ±3% on instructions per operation. A neutral control requires at least eight qualified slots and all qualified changes within ±3%. The runner therefore recorded zero candidate pairs for drag and scroll. Refresh-slot coalescing stays opt-in.

Both labels used shipping coalescing. Each 20-second block posted 2,400 native drag moves at 120 Hz with display sync on and screen recording off. The fixed operation count includes moves coalesced before presentation. The native input driver runs inside the Lab process, so its work is included alongside application work. One unscored warmup preceded the ten alternating pairs. Seven first-pass pairs failed the load rule and were each retried once after slot ten.

All 34 timed blocks returned V6 instructions, cycles and energy for the Lab PID. The native helper took cumulative readings at both Mach boundaries alongside process user and system time. The runner stored the integer endpoints, checked their timing and subtracted before normalizing. Each accepted pair below contributes one percentage change, 100 × (B − A) / A. Arm medians and the combined block range use the ten accepted blocks.

| Metric per posted move | A median | B median | Block min–max, both labels | Median paired change | Min to max paired change | Spread (points) | Within ±3% |
|---|---:|---:|---:|---:|---:|---:|---:|
| Retired instructions (millions) | 3.354 | 3.127 | 3.035–3.399 | -6.77% | -10.71% to +9.00% | 19.71 | 1/5 |
| Cycles (millions) | 3.575 | 3.486 | 3.347–3.610 | -2.47% | -6.84% to +1.71% | 8.56 | 3/5 |
| Energy (µJ) | 441.332 | 416.748 | 389.466–445.181 | -5.31% | -12.52% to +5.68% | 18.20 | 0/5 |
| Process CPU time (ms) | 2.367 | 2.290 | 2.272–2.405 | -2.19% | -5.56% to -0.38% | 5.18 | 3/5 |

Process CPU time had the narrowest paired spread (5.18 points), and instructions had the widest (19.71). All four metrics had at least one qualified change outside ±3%. The data establish no stable deciding metric on this run.

| Slot | Order | Initial load A / B (%) | Retry load A / B (%) | Instructions Δ | Cycles Δ | Energy Δ | CPU time Δ |
|---:|---|---:|---:|---:|---:|---:|---:|
| 1 | AB | 22.20 / 48.75 | 24.43 / 23.08 | -7.50% | -3.37% | -5.31% | -2.19% |
| 2 | BA | 25.71 / 16.30 | 18.88 / 30.68 | — | — | — | — |
| 3 | AB | 16.16 / 14.13 | — | -2.49% | -0.42% | -4.12% | -0.38% |
| 4 | BA | 15.44 / 16.65 | — | -10.71% | -6.84% | -12.52% | -5.56% |
| 5 | AB | 32.03 / 17.38 | 22.06 / 24.23 | -6.77% | -2.47% | -6.67% | -3.25% |
| 6 | BA | 17.76 / 24.59 | 54.92 / 17.52 | — | — | — | — |
| 7 | AB | 18.44 / 23.07 | — | +9.00% | +1.71% | +5.68% | -1.14% |
| 8 | BA | 21.69 / 13.84 | 18.39 / 29.99 | — | — | — | — |
| 9 | AB | 17.15 / 85.49 | 22.88 / 14.51 | — | — | — | — |
| 10 | BA | 16.67 / 24.70 | 18.44 / 34.08 | — | — | — | — |

Slots 2, 6 and 10 exceeded 30% of one core on retry. Slots 8 and 9 exceeded the five-point balance limit on retry. The remaining process-time diagnostics, as medians of qualified blocks, were 2.770 / 2.665 ms per attempted present and 0.2840 / 0.2749 CPU s/s (A / B).

**Adoption gate INCONCLUSIVE.** The 98% one-refresh target, comparative input→Metal latency and candidate instructions verdict remain unmeasured. The prior screen oracle had zero failures in 25,750 images on the earlier build. This control used a rebuilt Lab and native helper, and no new candidate or screen runs were launched.

Raw results are under `target/headstart/p2-3b/instructions/captures/`. Each block has the PID, counter flavor, raw boundaries, deltas and per-operation values, Metal cadence and latency, both CPU time diagnostics, the top five included background processes, and separate WindowServer and kernel_task readings. `build.json` identifies the frozen tools.

## Interleaved 20-second blocks, 29 November 2026

**Adoption gate INCONCLUSIVE.** Six of ten identical-binary drag slots qualified. Eight were required, and three of the six qualified changes exceeded the ±3% repeatability band. Regular drag and scroll each have 0/10 candidate A/B pairs. Candidate cadence, latency and CPU could therefore supply no adoption verdict. The existing independent screen oracle found zero failures in 25,750 images on the same frozen build.

Both control labels used shipping coalescing, the same executable and settings, a 120 Hz native drag script, display sync on and screen recording off. One 20-second warmup preceded the ten slots. Each timed block scheduled 2,400 events. CPU is process user + system time per attempted present, with percentages calculated as (B − A) / A regardless of chronological order. The seven rejected first-pass slots each received at most one fresh pair after slot ten. No qualified slot was retried.

| Control slot | Order | First background A / B (% of one core) | Retry background A / B (%) | Qualified CPU change or final rejection |
|---:|---|---:|---:|---|
| 1 | AB | 22.23 / 16.31 | 8.68 / 11.20 | -1.67% |
| 2 | BA | 13.25 / 50.98 | 13.29 / 95.18 | Over 30% |
| 3 | AB | 85.57 / 15.29 | Clock mismatch | Clock mismatch |
| 4 | BA | 16.18 / 18.55 | — | -6.41% |
| 5 | AB | 54.97 / 18.78 | 42.60 / 9.70 | Over 30% |
| 6 | BA | 22.47 / 14.73 | 10.69 / 15.60 | +2.33% |
| 7 | AB | 10.25 / 50.90 | 35.86 / 27.72 | Over 30% |
| 8 | BA | 15.75 / 18.15 | — | -9.83% |
| 9 | AB | 24.58 / 17.56 | 18.58 / 14.19 | -1.80% |
| 10 | BA | 20.06 / 21.29 | — | -10.89% |

Across qualified slots, median CPU change was -4.10%, ranging from -10.89% to +2.33% (spread 13.22 points). The −6.41%, −9.83% and −10.89% changes occurred in B-first slots. Both sides ran the same code. These data cannot establish a candidate speedup.

| Control label | Presented frames (sum) | One-refresh share of changed intervals | Motion p95 (ms) | Input→Metal median / p95 (ms) | CPU ms/attempt | CPU s/s |
|---|---:|---:|---:|---:|---:|---:|
| A | 12,255 | 82.81% | 16.67 | 31.14 / 34.20 | 2.748 | 0.2828 |
| B | 12,396 | 84.19% | 16.67 | 27.52 / 33.20 | 2.608 | 0.2689 |

The macOS kernel CPU counter had one-second resolution. One second over a 20-second block is five percentage points of one core, the same size as the balance limit. The qualification table uses the recorded values without rounding them for admission.

The share pools interval counts across qualified blocks. Timing and CPU columns show the median of the six corresponding block statistics. Background samples, the top five included processes and separate WindowServer and kernel_task readings are saved per completed block under `target/headstart/p2-3b/interleaved-final/short-blocks/`.

**Capture integrity.** Slot 3’s retry stopped in A when the Metal callback and input clocks disagreed by 1.042 ms, above the existing 1 ms tolerance. That block has no saved load summary and B did not run. The slot was rejected. The runner now retains the block’s CPU/load evidence and rejects the pair on this clock error. The remaining scheduled retries used the same binaries and settings. An earlier run warmed the identical control twice. Its 5/10 qualified slots and all its timings were excluded from the result above.

## Paired retest with the 30% ceiling and 5-point balance rule

**Adoption gate INCONCLUSIVE.** One of five identical-binary controls qualified. The second slot exhausted its initial attempt and three retries. Regular drag and scroll each have 0/5 A/B pairs. The 98% one-refresh target, comparative latency and process CPU verdict consequently remain open. The independent screen oracle on these executable hashes had zero failures in 25,750 images across both arms and workloads.

Both control arms used shipping coalescing, the same frozen Lab executable, synchronized Metal presentation timestamps, direct launch and the 120 Hz native event driver. Screen recording was off. Each completed arm posted 7,200 inputs over 60 seconds. The runner saved the top five processes before and during each arm. Preflight and timed load comparisons both use percentages of one core. The letters identify positions in the paired analysis. Both controls ran A.

| Control slot / try | Order | Preflight A / B (%) | Timed A / B (%) | Outcome |
|---|---|---:|---:|---|
| 1/1 | AB | 7.65 / — | 44.67 / — | timed A background 44.67% outside 0–30% of one core |
| 1/2 | AB | 10.74 / 15.18 | 19.05 / 21.87 | Qualified, CPU change −1.73% |
| 2/1 | BA | 7.81 / 4.12 | 45.99 / 26.29 | timed A background 45.99% outside 0–30% of one core |
| 2/2 | BA | 11.42 / 13.33 | 27.20 / 21.40 | background 27.20/21.40% (difference 5.80) |
| 2/3 | BA | — / 15.36 | — / 30.31 | timed B background 30.31% outside 0–30% of one core |
| 2/4 | BA | 12.40 / 14.89 | 30.93 / 25.76 | timed A background 30.93% outside 0–30% of one core |

**Qualified control only.** CPU per attempted present went from 2.742 to 2.694 ms (−1.73%). A single pair falls within the tolerance but cannot establish five-pair neutrality. Each row below is one arm of that control.

| Arm | Present attempts | Presented frames | Changed intervals at one refresh | Motion p95 (ms) | Input→Metal median / p95 (ms) | Process CPU (s/s) |
|---|---:|---:|---:|---:|---:|---:|
| A | 6,252 | 6,248 | 84.92% | 16.67 | 27.93 / 28.27 | 0.2857 |
| B | 6,260 | 6,255 | 85.08% | 16.67 | 32.67 / 33.01 | 0.2811 |

<details><summary>Timed background processes by capture (% of one core)</summary>

| Slot/try, arm | WindowServer | kernel_task | Top five included background processes |
|---|---:|---:|---|
| 1/1 A | 47.82 | 16.56 | duetexpertd 20.56, WidgetRenderer_Activities 4.77, cloudd 1.95, launchd 1.70, com.apple.DriverKit-AppleBCMWLAN 1.22 |
| 1/2 A | 47.94 | 14.90 | WidgetRenderer_Activities 4.79, cloudd 3.57, launchd 1.60, AXVisualSupportAgent 0.85, logd 0.83 |
| 1/2 B | 47.90 | 14.90 | WidgetRenderer_Activities 4.88, cloudd 3.40, launchd 1.62, airportd 1.02, com.apple.DriverKit-AppleBCMWLAN 0.97 |
| 2/1 A | 47.27 | 16.56 | duetexpertd 20.76, WidgetRenderer_Activities 4.77, cloudd 3.59, launchd 1.57, com.apple.DriverKit-AppleBCMWLAN 1.42 |
| 2/1 B | 47.87 | 14.90 | bird 5.00, WidgetRenderer_Activities 4.92, fileproviderd 2.23, cloudd 2.08, launchd 1.63 |
| 2/2 A | 47.69 | 14.90 | bird 5.30, WidgetRenderer_Activities 4.89, fileproviderd 2.32, cloudd 2.03, launchd 1.65 |
| 2/2 B | 47.57 | 14.90 | WidgetRenderer_Activities 4.69, cloudd 1.90, launchd 1.53, com.apple.DriverKit-AppleBCMWLAN 0.97, AXVisualSupportAgent 0.82 |
| 2/3 B | 47.64 | 14.90 | bird 5.37, WidgetRenderer_Activities 4.75, cloudd 3.90, fileproviderd 2.77, launchd 1.57 |
| 2/4 A | 47.76 | 16.56 | WidgetRenderer_Activities 4.98, bird 4.97, cloudd 4.00, fileproviderd 2.57, launchd 1.58 |
| 2/4 B | 48.02 | 16.56 | WidgetRenderer_Activities 4.97, deleted_helper 4.05, cloudd 3.77, launchd 1.47, logd 0.88 |

</details>

The per-arm result and preflight JSON files are under `target/headstart/p2-3b/paired-30-5/paired-controls/` in the measurement worktree. They include raw load samples, process identities, timing and thermal data. The earlier 10% results below retain their original thresholds.

## Idle recheck — 29 November, 21:41–21:46 UTC

The five consecutive 60-second windows had a median background load of **26.76% of one core**. All five exceeded the 10% ceiling. Lab and the screen observer were closed; the sampler verified their absence at both ends of every window. macOS reported no thermal or performance warning at any boundary. WindowServer and kernel_task are shown separately and excluded from background.

| Minute | Start UTC | Background % | WindowServer % | kernel_task % | Top ten background processes (% of one core) |
|---:|---|---:|---:|---:|---|
| 1 | 21:41:39 | 134.97 | 21.30 | 9.92 | siriactionsd 96.55, WidgetRenderer_Activities 3.43, cloudd 2.98, airportd 2.45, launchd 1.10, com.apple.DriverKit-AppleBCMWLAN 1.00, mdbulkimport 0.90, linkd 0.77, WiFiAgent 0.72, axassetsd 0.68 |
| 2 | 21:42:40 | 77.98 | 22.05 | 9.92 | siriactionsd 53.87, bird 3.73, WidgetRenderer_Activities 3.56, fileproviderd 2.53, airportd 2.43, cloudd 1.42, WiFiAgent 0.78, launchd 0.75, com.apple.DriverKit-AppleBCMWLAN 0.72, AXVisualSupportAgent 0.55 |
| 3 | 21:43:41 | 20.62 | 20.83 | 11.58 | WidgetRenderer_Activities 3.70, airportd 2.70, cloudd 1.35, com.apple.DriverKit-AppleBCMWLAN 1.35, launchd 1.27, wifianalyticsd 0.97, WiFiAgent 0.88, AXVisualSupportAgent 0.70, corebrightnessd 0.58, ControlCenter 0.58 |
| 4 | 21:44:42 | 26.76 | 20.45 | 9.92 | WidgetRenderer_Activities 3.51, bird 3.06, airportd 2.83, cloudd 2.66, fileproviderd 1.75, launchd 1.35, com.apple.DriverKit-AppleBCMWLAN 1.07, WiFiAgent 0.85, AXVisualSupportAgent 0.72, wifianalyticsd 0.70 |
| 5 | 21:45:43 | 17.05 | 20.55 | 9.92 | WidgetRenderer_Activities 3.61, launchd 1.40, cloudd 1.30, wifianalyticsd 1.10, com.apple.DriverKit-AppleBCMWLAN 1.00, AXVisualSupportAgent 0.73, airportd 0.63, ControlCenter 0.57, corebrightnessd 0.50, clocksyncd 0.47 |

Across the five minutes, the largest time-weighted mean CPU shares among processes observed in every sample were `siriactionsd` 30.09%, `WidgetRenderer_Activities` 3.56%, `airportd` 2.21%, `cloudd` 1.94%, `bird` 1.37%, `launchd` 1.17%, `com.apple.DriverKit-AppleBCMWLAN` 1.03%, `fileproviderd` 1.00%, `WiFiAgent` 0.66%, `AXVisualSupportAgent` 0.64%. `siriactionsd` accounted for 96.55% and 53.87% of one core in the first two minutes. The last three background readings also exceeded the ceiling.

**Adoption gate: INCONCLUSIVE.** The idle stop rule prevented the identical-binary A/A control and all ten A/B pairs. Drag and scroll each have 0/5 qualified pairs. The earlier zero-failure screen oracle covers the same frozen build. Sustained cadence, comparative latency and CPU remain unverified. The switch stays opt-in.

## Scheduling

The previous scheduler delays a second submission until one period after the previous build or submission. A build just before a refresh can therefore exclude a fresh input just after it. B takes a display edge as its phase origin and computes the first slot boundary strictly after that surface's previous admission. A single existing timer wakes the window at the earliest pending surface boundary and builds from the latest input state. Each surface keeps its own build, submission and pending-version state. A stale or superseded submission cannot cancel a newer pending version. The renderer still checks drawable capacity and presentation order.

On macOS 14 and later, the Metal display link supplies its target presentation time. While immediate input has detached that link, a synchronized drawable's presented handler supplies an observed display edge. Both use the QuartzCore host clock. Moving the window to another screen invalidates the phase and outstanding old-screen observations. With no fresh observation the scheduler uses its previous rolling interval. Selecting the older display-link path logs `unsupported` and keeps that interval.

## Method

The release Lab and its native helper are identical across arms. Each capture drives either a rectangle over a second rectangle or a scrolling list in a 1200 × 800 pt window at 2×. The regular driver schedules native events against absolute 120 Hz deadlines. The posted driver waits a period after posting each event. The screen observer decodes physical positions from complete ScreenCaptureKit images and checks them against the native input ledger. It saves a PNG for a missing, unmatched or backward position.

The one-refresh share uses intervals between changes of the displayed position. Motion p95 uses those same intervals. Input-to-display latency joins the native posting timestamp of the visible position to its first ScreenCaptureKit display time. Builds are counted at CPU draw entry. Process CPU includes user and system time from all Lab threads, including the native event driver. The P verdict uses CPU per attempted present. Screen-step p95 includes unchanged complete images, whose step is zero. CPU seconds per second are also reported because scheduling can change the number of attempts.

The runner checks thermal status and measures background CPU before each comparison arm and over its timed window. It excludes the Lab, its runner and screen sampler, Codex and its agents, WindowServer and kernel_task. The last two are reported separately. The ceiling for this original P2-3 run was 10% of one core. A workload needs five qualified adjacent A/B pairs, alternating order. Each pair has a 20-minute quiet wait and at most three retries. C is a standalone reference and does not enter the verdict.

## Original P2-3 reproduction

The commands in this section describe the original SCK-based comparison at commit `001ea4354`. For current measurements use the P2-3b commands at the end of this report.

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

## P2-3b — isolate screen recording from the CPU comparison

Five no-Lab windows measured **19.63%, 24.28%, 21.24%, 84.18%, 19.06%** of one core. Median **21.24%**. **5/5** exceeded 10%.
The owner’s idle stop rule applies. Step B stopped before the A/A control. The adoption gate is **INCONCLUSIVE**. The subsequent owner decision and 30% retest are recorded above.

Each condition ran for 60 seconds. Five no-Lab anchors bracketed four blocks. Odd blocks ran focused Lab idle without and with recording, then regular drag without and with recording. Even blocks reversed that order. All Lab conditions used the same frozen binary, 1200 × 800 pt at 2×, the stock profile, synchronized drawables and damage off. Idle used a focused text field without scripted input. Background excludes the Lab, explicit benchmark and observer processes, Codex and its agents, WindowServer and kernel_task. The latter two are reported separately. System services such as replayd remain chargeable.

| Condition | Windows | Background median % | Min–max % | replayd median % | AXVisualSupportAgent median % | WindowServer median % | kernel_task median % |
|---|---:|---:|---:|---:|---:|---:|---:|
| mac-idle | 5 | 21.24 | 19.06–84.18 | 0.02 | 0.77 | 19.00 | 11.57 |
| idle-off | 4 | 25.21 | 18.71–32.12 | 0.03 | 0.96 | 22.15 | 9.93 |
| idle-on | 4 | 23.30 | 20.39–25.38 | 1.72 | 0.74 | 19.70 | 11.59 |
| drag-off | 4 | 40.68 | 26.50–66.66 | 0.04 | 0.79 | 48.19 | 15.73 |
| drag-on | 4 | 33.32 | 28.57–74.05 | 5.06 | 0.83 | 52.50 | 21.52 |

### Change associated with recording

Values below are medians of the four within-block recording-on minus recording-off differences, in percentage points of one core. A named process contributes only where it has a validated CPU delta in both arms. The remainder includes other system services and unrelated background variation. Positive deltas describe associations for this session.

| Scene | Total background | replayd | AXVisualSupportAgent | Remaining background | Other processes with the three largest median increases |
|---|---:|---:|---:|---:|---|
| idle | -2.43 | +1.68 | -0.22 | -3.83 | bird +0.98, ServiceExtension +0.61, fileproviderd +0.35 |
| drag | +6.82 | +5.00 | +0.03 | +1.70 | wifianalyticsd +0.51, PerfPowerServices +0.30, corebrightnessd +0.24 |

For drag, the four total background differences were −38.09, +19.20, +4.97 and +8.67 points. This variation explains why the median paired difference is positive even though the four standalone drag-on readings have a lower median than drag-off. Each process column takes its own median, so the columns need not sum exactly. Recording consistently increased replayd activity. AXVisualSupportAgent showed little change during drag. Background variation was already present with no Lab or observer: mobileassetd and duetexpertd accounted for 53.75 points in the 84.18% idle window; even the other four idle windows exceeded the ceiling.

### All load windows

Percentages refer to one core. Each list ranks the ten busiest background PIDs over the full minute.

| Block | Condition | Background % | WindowServer % | kernel_task % | Top ten processes (% CPU) |
|---:|---|---:|---:|---:|---|
| 1 | mac-idle | 19.63 | 21.40 | 11.58 | WidgetRenderer_Activities 3.78, cloudd 2.61, bird 2.50, com.apple.DriverKit-AppleBCMWLAN 1.08, launchd 0.95, fileproviderd 0.93, wifianalyticsd 0.68, AXVisualSupportAgent 0.65, airportd 0.62, rtcreportingd 0.53 |
| 1 | idle-off | 32.12 | 22.28 | 9.93 | WidgetRenderer_Activities 4.98, rtcreportingd 4.78, cloudd 3.32, bird 2.73, launchd 1.65, com.apple.DriverKit-AppleBCMWLAN 1.52, fileproviderd 1.17, AXVisualSupportAgent 0.97, airportd 0.97, wifianalyticsd 0.95 |
| 1 | idle-on | 25.38 | 21.28 | 13.24 | WidgetRenderer_Activities 3.69, bird 2.33, ServiceExtension 2.27, replayd 1.80, cloudd 1.80, fileproviderd 1.30, launchd 0.90, com.apple.DriverKit-AppleBCMWLAN 0.85, PerfPowerServices 0.77, corebrightnessd 0.75 |
| 1 | drag-off | 66.66 | 47.55 | 16.56 | contactsd 16.51, MacInCallService 8.25, WidgetRenderer_Activities 5.07, bird 4.49, cloudd 2.32, launchd 1.52, fileproviderd 1.22, mobileassetd 1.20, logd 1.12, com.apple.DriverKit-AppleBCMWLAN 0.95 |
| 1 | drag-on | 28.57 | 52.26 | 21.52 | replayd 5.05, WidgetRenderer_Activities 4.35, bird 3.10, cloudd 2.77, launchd 1.15, fileproviderd 0.92, logd 0.87, AXVisualSupportAgent 0.80, ServiceExtension 0.80, corebrightnessd 0.77 |
| 2 | mac-idle | 24.28 | 20.93 | 11.57 | WidgetRenderer_Activities 3.78, bird 2.50, cloudd 2.20, fileproviderd 1.47, airportd 1.23, launchd 1.10, com.apple.DriverKit-AppleBCMWLAN 1.05, AXVisualSupportAgent 0.77, corebrightnessd 0.67, ControlCenter 0.62 |
| 2 | drag-on | 74.05 | 52.25 | 21.52 | IMTransferAgent 8.37, com.apple.DriverKit-AppleBCMWLAN 5.47, replayd 4.97, WidgetRenderer_Activities 4.23, bird 3.02, opendirectoryd 2.30, launchd 1.62, cloudd 1.52, corespotlightd 1.25, logd 1.10 |
| 2 | drag-off | 54.85 | 48.33 | 16.55 | duetexpertd 19.52, WidgetRenderer_Activities 5.10, bird 4.70, cloudd 2.33, com.apple.DriverKit-AppleBCMWLAN 2.28, fileproviderd 2.08, launchd 1.60, ServiceExtension 1.05, logd 0.93, AXVisualSupportAgent 0.80 |
| 2 | idle-on | 25.16 | 20.50 | 11.59 | WidgetRenderer_Activities 3.59, bird 2.45, cloudd 2.12, replayd 1.82, ServiceExtension 1.22, fileproviderd 1.00, launchd 0.93, com.apple.DriverKit-AppleBCMWLAN 0.77, AXVisualSupportAgent 0.75, corebrightnessd 0.67 |
| 2 | idle-off | 31.20 | 22.01 | 9.94 | WidgetRenderer_Activities 4.80, PerfPowerServices 3.22, cloudd 3.05, bird 2.79, runningboardd 2.72, launchd 1.85, fileproviderd 1.07, com.apple.DriverKit-AppleBCMWLAN 0.98, AXVisualSupportAgent 0.95, analyticsd 0.92 |
| 3 | mac-idle | 21.24 | 19.00 | 9.92 | WidgetRenderer_Activities 3.55, bird 2.41, cloudd 2.41, fileproviderd 1.40, launchd 1.20, com.apple.DriverKit-AppleBCMWLAN 0.97, ServiceExtension 0.77, AXVisualSupportAgent 0.68, analyticsd 0.65, corebrightnessd 0.58 |
| 3 | idle-off | 18.71 | 22.49 | 9.93 | WidgetRenderer_Activities 4.94, cloudd 2.12, launchd 1.63, airportd 1.15, com.apple.DriverKit-AppleBCMWLAN 1.02, AXVisualSupportAgent 0.93, corebrightnessd 0.72, ControlCenter 0.65, clocksyncd 0.57, nsurlsessiond 0.35 |
| 3 | idle-on | 21.44 | 18.91 | 9.94 | WidgetRenderer_Activities 3.60, bird 2.35, cloudd 2.35, replayd 1.63, launchd 0.97, fileproviderd 0.88, com.apple.DriverKit-AppleBCMWLAN 0.73, corebrightnessd 0.73, AXVisualSupportAgent 0.72, ControlCenter 0.57 |
| 3 | drag-off | 26.50 | 48.06 | 14.90 | bird 4.89, WidgetRenderer_Activities 4.77, cloudd 3.67, fileproviderd 2.12, launchd 1.45, com.apple.DriverKit-AppleBCMWLAN 0.88, logd 0.87, AXVisualSupportAgent 0.78, nsurlsessiond 0.58, ControlCenter 0.55 |
| 3 | drag-on | 31.47 | 52.74 | 19.86 | replayd 5.07, WidgetRenderer_Activities 4.45, bird 2.98, cloudd 1.98, launchd 1.43, wifianalyticsd 1.17, com.apple.DriverKit-AppleBCMWLAN 1.13, fileproviderd 1.07, logd 0.88, AXVisualSupportAgent 0.85 |
| 4 | mac-idle | 84.18 | 12.69 | 11.57 | mobileassetd 31.82, duetexpertd 21.93, WidgetRenderer_Activities 3.30, bird 2.48, cloudd 2.33, launchd 1.55, com.apple.DriverKit-AppleBCMWLAN 1.52, airportd 1.13, runningboardd 0.98, fseventsd 0.92 |
| 4 | drag-on | 35.17 | 53.19 | 21.52 | replayd 5.15, WidgetRenderer_Activities 4.44, bird 2.72, cloudd 2.23, fileproviderd 1.63, launchd 1.25, wifianalyticsd 1.02, com.apple.DriverKit-AppleBCMWLAN 1.02, logd 0.90, AXVisualSupportAgent 0.87 |
| 4 | drag-off | 26.50 | 48.36 | 13.25 | WidgetRenderer_Activities 5.04, bird 4.70, cloudd 2.32, launchd 1.43, fileproviderd 1.37, com.apple.DriverKit-AppleBCMWLAN 1.13, logd 0.85, AXVisualSupportAgent 0.83, ControlCenter 0.55, corebrightnessd 0.53 |
| 4 | idle-on | 20.39 | 17.97 | 11.59 | WidgetRenderer_Activities 3.63, bird 2.45, cloudd 2.23, replayd 1.55, fileproviderd 1.37, launchd 0.98, com.apple.DriverKit-AppleBCMWLAN 0.80, AXVisualSupportAgent 0.75, corebrightnessd 0.73, ControlCenter 0.53 |
| 4 | idle-off | 19.21 | 19.44 | 9.93 | WidgetRenderer_Activities 4.85, cloudd 2.22, launchd 1.78, AXVisualSupportAgent 0.97, com.apple.DriverKit-AppleBCMWLAN 0.93, airportd 0.78, corebrightnessd 0.72, ControlCenter 0.67, IntelligencePlatformComputeService 0.63, clocksyncd 0.57 |
| 5 | mac-idle | 19.06 | 12.79 | 8.27 | WidgetRenderer_Activities 3.23, bird 2.50, cloudd 2.43, launchd 1.00, com.apple.DriverKit-AppleBCMWLAN 0.95, fileproviderd 0.93, AXVisualSupportAgent 0.80, corebrightnessd 0.65, ControlCenter 0.60, clocksyncd 0.53 |

### Screen correctness

These are independent 60-second ScreenCaptureKit runs with the regular driver. Every complete screen image was checked against the input ledger.

| Workload | Arm | Input posts | Screen images | Visible changes | Failed images |
|---|---|---:|---:|---:|---:|
| drag | A | 7200 | 5977 | 5920 | 0 |
| drag | B | 7200 | 6608 | 6586 | 0 |
| scroll | A | 7200 | 6486 | 6391 | 0 |
| scroll | B | 7200 | 6679 | 6677 | 0 |

### Metal clock and CPU verdict

The runner joins the painted card origin or list offset to the CPU draw and the committed drawable. For each positive presentedTime it resolves the position to the originating native event. A zero presentation time contributes to the unshown count. Repeated positions count as presentations and are excluded from the changed-position cadence. The P verdict uses process user + system seconds divided by attempted presents. Raw CPU seconds per second use the same 60-second window.

| Workload | Qualified pairs | Cadence and input→present latency | CPU verdict |
|---|---:|---|---|
| Regular drag | 0/5 | Unmeasured under the comparison rule | INCONCLUSIVE |
| Regular scroll | 0/5 | Unmeasured under the comparison rule | INCONCLUSIVE |

The no-recording drag controls from the load diagnosis also exercised the Metal join for four full minutes. The table gives raw measurements from baseline arm A only. These minutes were selected by the diagnostic schedule and do not qualify for a paired verdict.

| Block | Presented frames | Changed positions | One-refresh share % | Motion p95 ms | Input→Metal median / p95 ms | CPU ms/attempt | CPU s/s |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1 | 6338 | 6338 | 86.52 | 16.67 | 32.80 / 33.15 | 3.140 | 0.332 |
| 2 | 6177 | 6177 | 83.68 | 16.67 | 27.36 / 35.59 | 2.668 | 0.275 |
| 3 | 6037 | 6037 | 80.86 | 16.67 | 27.18 / 35.49 | 2.946 | 0.297 |
| 4 | 6075 | 6075 | 81.66 | 16.67 | 26.14 / 34.51 | 3.048 | 0.309 |

Validation passed with 1,878 tests passed, 7 ignored and 0 failed in `scripts/check.sh`, 758 source-verification tests and all nine native Metal proofs. The phase switch remains off by default.

Reproduce with the frozen tools and a fresh results directory:

```sh
out=target/headstart/p2-3b
scripts/perf/build_p2_motion.sh "$out/bin"
for stage in load-study oracle pairs; do
  python3 scripts/perf/run_p2_refresh_slots.py "$out/bin" "$out/captures" "$stage" || break
done
```
