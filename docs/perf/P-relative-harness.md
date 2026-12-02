# Stage P relative benchmark harness

P1 is integrated. The historical P1 run establishes no CPU speedup. Its F0 background and system-service readings are withdrawn for performance comparisons. For example, the first F0 idle control recorded a 19.145 ms host interval, 409.09% host busy, 5,223.35% WindowServer and 0.00% residual background. The 60 draws themselves consumed 0.990 ms of process CPU in total.

## What went wrong

The start boundary ran `top` before reading the host clock. The end boundary read that clock before starting another `top`. Both long-running services had cumulative times displayed in whole seconds. One displayed second divided by 19.145 ms yields 5,223%. Clamping a negative residual to zero disguised the inconsistency. The F0 load interval also included fixture setup, while the app CPU numerator covered only the short inner loop.

## Replacement

The Lab and F0 capture their own user and system CPU with `getrusage(RUSAGE_SELF)`. Their optional boundary helper blocks on a pipe throughout the workload. On this Mac direct libproc reads of WindowServer and PID 0 return EPERM. The helper reads the native process table for cumulative CPU, PID, start time and executable. It reads PID 0 through the system copy of `top` and identifies that task by boot-session UUID. Each source has two monotonic timestamps and a recorded scan width. The kernel scan sits outside the host and process boundaries. WindowServer CPU resolves to 0.01 s. Kernel CPU can resolve to only 1 s, equivalent to 1.67 percentage points over 60 s.

Background is host busy minus app, runner, boundary sampler, Codex/ChatGPT and their shells and agents, WindowServer and kernel_task, in percent of one core. The sampler checks host counter continuity, identity, capacity, per-PID monotonicity, app CPU against its process-table delta, and the residual against surviving background processes. The host residual includes exited processes. Missing, negative, physically impossible or inconsistent samples are rejected with a reason. A genuine measured zero is possible. Raw counter endpoints, scan widths and clocks are retained with each sample.

F0 runs one fixture and one warmup batch before measuring. Each arm runs the same fixed number of batches, sized from pilots of both binaries. Scroll alternates ±84 px over 5,000 rows. Typing repeats 100 inserts and 100 backspaces in a 10,000-line editor to restore the same starting text each batch. Idle draws the same 60 panels and forced redraw updates 1,000 rows. The frame counter includes explicit draws and automatic draws during event dispatch. Each explicit draw clears its element arena. Each operation makes one explicit headless draw. Physical presents are zero. Reported F0 latency is elapsed dispatch-through-draw time, separate from process CPU. G0 runs its deterministic scripted input stream after normal warmup for 60 s. Actual draw, attempted present, completed GPU frame and input-to-displayed-version samples are counted separately.

The initial control uses the **same frozen executable twice** for F0 forced redraw, where the old sampler could not distinguish service CPU from rounding. Five adjacent matched pairs alternate AB, BA, AB, BA, AB. The P1 rerun then uses the pre-P1 and integrated binaries in the same order. Every pair checks the display mode, warmup, inputs, completed work and thermal state. Each arm must measure at least 60 s. For each measured arm, both its 10 s preflight and its in-window background CPU must be at most 10% of one core. This also applies to the first A/A arm. A rejected attempt waits 60 s. After three retries of a slot, the experiment stops. Five qualified pairs are required for a verdict. A repeatable directional effect on identical binaries stops the P1 comparison. The primary metric is process CPU per attempted present (per draw for F0). Each arm also reports CPU per completed operation, where applicable.

## Reproducing the comparison

Prepare two worktrees at the revisions to compare. For historical revisions, apply the same harness-only changes to both, including the Lab F0 bench target and the Lab's boundary instrumentation. Freeze the binaries before starting a measurement. Use absolute paths to new output directories. Run from the harness checkout on the measurement Mac.

```sh
scripts/perf/freeze_relative.sh "$BEFORE_WORKTREE" "$OUTPUT/before"
scripts/perf/freeze_relative.sh "$AFTER_WORKTREE" "$OUTPUT/after"
python3 scripts/perf/run_relative.py "$OUTPUT/before" "$OUTPUT/after" "$OUTPUT/pairs"
python3 scripts/perf/report_relative.py "$OUTPUT/pairs"
```

The runner checks compiler and harness fingerprints across builds and binary SHA-256 before and after the experiment. Both arms force `RUSTUI_G5_PROFILE=1`. Each arm saves every effective `RUSTUI_*` and `GPUI_FAST_*` value plus the SHA-256 of their canonical JSON in a companion `.config.json` file. A mismatch invalidates the pair. Both arms use the same Lab switches, with damage off, buffered logs and input-latency diagnostics. The headless arm writes one timing record after the loop. Pair JSON retains both arms, sample counts, rejected trials, WindowServer, kernel_task and thermal evidence. The Markdown summary reports individual paired changes, medians, extrema and range.

## P1 retest, 28 November 2026

These historical results used a 150% per-arm ceiling, a 15-point balance limit and `RUSTUI_G5_PROFILE=0`. They predate the 10% rule and per-arm configuration fingerprints. The historical F0 fixture counted operations as draws and discarded its arena cleanup tokens. Its per-operation timings describe that fixture only. Its draw counts and per-draw timings cannot establish a steady-state baseline. G0 used a separate native fixture.

The A/A control was NEUTRAL. Both arms performed exactly 13,500 forced redraws per capture. Their median process CPU per operation was 5.407 and 5.433 ms. The median paired change was +0.41%, with all five changes between −1.22% and +1.82%. WindowServer and kernel_task accounted for 35.51% and 12.23% of one core in the first A arm over 72.83 s.

Five of nine P1 workloads reached five qualified pairs. Hover and idle were NEUTRAL. Typing, log and drag were INCONCLUSIVE. P1 shows no demonstrated CPU gain or regression in these results. The pre-P1 release used `46bf8878c` plus the same benchmark instrumentation as the integrated `fb57cd5d3` release.

Ten complete pairs failed the background rule and two retries stopped at preflight. The initial F0 scroll calibration extrapolated 548,400 operations from a 0.19 s pilot. Its A arm exceeded the 180 s timeout, produced no completed-operation or CPU record and was discarded. Calibration now increases batch size in steps and verifies the full chosen count on both executables before timing. On the same frozen binaries, 60,000 draws took 9.24 s in a diagnostic. The qualified pair performed 330,900 draws per arm in 87.710 and 87.688 s. The original measurement timebox had insufficient time for another complete pair. F0 scroll has one pair; F0 typing, idle and forced redraw have zero P1 pairs. The five forced-redraw A/A pairs belong only to the control.

The first table reports individual paired changes and their spread. The arm table separates elapsed time, app CPU, explicit draw and present counts, and latency. For idle there is no input operation or input-latency sample. The initial discarded scroll calibration is described above; its failed arm has no timing value.

| Comparison | Workload | Valid pairs / 5 | Metric | Median A / B | Paired changes (%) | Median change | Range (spread), pp | Verdict |
|---|---|---:|---|---:|---|---:|---:|---|
| AA | f0-forced | 5 | process_s_per_attempt | 0.0054071 / 0.0054325 | 1.69, -0.38, 1.82, -1.22, 0.41 | 0.41% | -1.22…1.82 (3.04) | NEUTRAL |
| AA | f0-forced | 5 | process_s_per_op | 0.0054071 / 0.0054325 | 1.69, -0.38, 1.82, -1.22, 0.41 | 0.41% | -1.22…1.82 (3.04) | NEUTRAL |
| AA | f0-forced | 5 | dispatch_draw_wall_ms_per_attempt | 5.4210606 / 5.4497827 | 1.68, -0.37, 1.82, -1.23, 0.46 | 0.46% | -1.23…1.82 (3.05) | NEUTRAL |
| AB | typing | 5 | process_s_per_attempt | 0.0216041 / 0.0214244 | 10.53, 8.00, -1.03, -7.68, -1.29 | -1.03% | -7.68…10.53 (18.21) | INCONCLUSIVE |
| AB | typing | 5 | process_s_per_op | 0.0176794 / 0.0175680 | 8.76, 6.49, -0.83, -6.36, -1.09 | -0.83% | -6.36…8.76 (15.12) | INCONCLUSIVE |
| AB | typing | 5 | draw_present_ms_per_attempt | 1.6053637 / 1.6151004 | 0.10, 0.65, -0.99, -0.90, 2.26 | 0.10% | -0.99…2.26 (3.26) | NEUTRAL |
| AB | hover | 5 | process_s_per_attempt | 0.0025707 / 0.0025603 | -0.51, -0.65, 0.89, 0.70, -0.66 | -0.51% | -0.66…0.89 (1.54) | NEUTRAL |
| AB | hover | 5 | process_s_per_op | 0.0025704 / 0.0025600 | -0.52, -0.65, 0.90, 0.69, -0.66 | -0.52% | -0.66…0.90 (1.56) | NEUTRAL |
| AB | hover | 5 | draw_present_ms_per_attempt | 1.7215262 / 1.7110303 | -0.66, -0.87, 1.57, 0.61, -0.69 | -0.66% | -0.87…1.57 (2.44) | NEUTRAL |
| AB | log | 5 | process_s_per_attempt | 0.0050187 / 0.0050409 | -9.12, 2.53, -0.86, 1.10, 10.47 | 1.10% | -9.12…10.47 (19.59) | INCONCLUSIVE |
| AB | log | 5 | process_s_per_op | 0.0048095 / 0.0048309 | -9.12, 2.53, -0.86, 1.10, 10.47 | 1.10% | -9.12…10.47 (19.59) | INCONCLUSIVE |
| AB | log | 5 | draw_present_ms_per_attempt | 2.7852602 / 2.7760025 | -9.68, 3.15, -1.09, 2.09, 10.59 | 2.09% | -9.68…10.59 (20.27) | INCONCLUSIVE |
| AB | drag | 5 | process_s_per_attempt | 0.0015950 / 0.0015752 | -0.75, 0.57, 0.94, -3.90, -0.93 | -0.75% | -3.90…0.94 (4.84) | INCONCLUSIVE |
| AB | drag | 5 | process_s_per_op | 0.0015950 / 0.0015752 | -0.75, 0.56, 0.94, -3.90, -0.93 | -0.75% | -3.90…0.94 (4.84) | INCONCLUSIVE |
| AB | drag | 5 | draw_present_ms_per_attempt | 0.5784562 / 0.5689215 | -2.08, 0.05, 1.59, -3.93, -0.46 | -0.46% | -3.93…1.59 (5.52) | INCONCLUSIVE |
| AB | idle | 5 | process_s_per_attempt | 0.0038455 / 0.0038538 | 0.16, -0.12, -0.67, 0.67, 1.36 | 0.16% | -0.67…1.36 (2.03) | NEUTRAL |
| AB | idle | 5 | draw_present_ms_per_attempt | 1.3873887 / 1.3877934 | 1.62, -0.19, -1.25, -3.00, 1.01 | -0.19% | -3.00…1.62 (4.62) | INCONCLUSIVE |
| AB | f0-scroll | 1 | process_s_per_attempt | 0.0002643 / 0.0002642 | -0.01 | -0.01% | -0.01…-0.01 (0.00) | INCONCLUSIVE |
| AB | f0-scroll | 1 | process_s_per_op | 0.0002643 / 0.0002642 | -0.01 | -0.01% | -0.01…-0.01 (0.00) | INCONCLUSIVE |
| AB | f0-scroll | 1 | dispatch_draw_wall_ms_per_attempt | 0.2650283 / 0.2649623 | -0.02 | -0.02% | -0.02…-0.02 (0.00) | INCONCLUSIVE |
| AB | f0-typing | 0 | — | — | — | — | — | INCONCLUSIVE |
| AB | f0-idle | 0 | — | — | — | — | — | INCONCLUSIVE |
| AB | f0-forced | 0 | — | — | — | — | — | INCONCLUSIVE |

| Comparison / workload / pair.try | Order | Outcome | Preflight background (% of one core) | Thermal |
|---|---|---|---|---|
| AA f0-forced 1.1 | AB | qualified | 78.46 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AA f0-forced 2.1 | BA | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AA f0-forced 3.1 | AB | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AA f0-forced 4.1 | BA | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AA f0-forced 5.1 | AB | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB typing 1.1 | AB | background 101.14/86.02% (difference 15.13) | 89.53 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB typing 1.2 | AB | qualified | 98.76 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB typing 2.1 | BA | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB typing 3.1 | AB | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB typing 4.1 | BA | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB typing 5.1 | AB | background 98.52/82.46% (difference 16.06) | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB typing 5.2 | AB | background 112.97/95.47% (difference 17.50) | 87.18 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB typing 5.3 | AB | qualified | 86.46 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB hover 1.1 | AB | qualified | 88.83 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB hover 2.1 | BA | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB hover 3.1 | AB | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB hover 4.1 | BA | background 159.14/156.93% (difference 2.20) | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB hover 4.2 | BA | preflight 210.62% exceeds 150% | 210.62 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB hover 4.3 | BA | preflight 187.80% exceeds 150% | 187.80 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB hover 4.4 | BA | qualified | 135.64 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB hover 5.1 | AB | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB log 1.1 | AB | qualified | 79.46 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB log 2.1 | BA | background 119.79/92.04% (difference 27.76) | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB log 2.2 | BA | qualified | 91.84 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB log 3.1 | AB | background 161.53/92.42% (difference 69.11) | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB log 3.2 | AB | background 112.91/94.30% (difference 18.61) | 86.47 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB log 3.3 | AB | qualified | 100.47 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB log 4.1 | BA | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB log 5.1 | AB | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB drag 1.1 | AB | qualified | 141.14 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB drag 2.1 | BA | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB drag 3.1 | AB | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB drag 4.1 | BA | background 90.36/110.82% (difference 20.45) | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB drag 4.2 | BA | qualified | 96.95 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB drag 5.1 | AB | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB idle 1.1 | AB | background 114.13/90.40% (difference 23.74) | 97.66 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB idle 1.2 | AB | qualified | 85.65 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB idle 2.1 | BA | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB idle 3.1 | AB | background 95.42/114.14% (difference 18.72) | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB idle 3.2 | AB | qualified | 80.58 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB idle 4.1 | BA | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB idle 5.1 | AB | qualified | — | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB f0-scroll 1.1 | AB | qualified | 98.77 | Note: No thermal warning level has been recorded / Note: No performance warning level has been recorded / Note: No CPU power status has been recorded |
| AB f0-scroll 2.1 | BA | measurement invalid: measurement timebox | — | See reason |

| Comparison / workload / pair.try | Arm | Seconds | Ops / draws / attempts / presents | App user / system s | Process CPU ms/op | Latency median / p95 ms (samples) | Background / WindowServer / kernel_task % |
|---|---|---:|---:|---:|---:|---:|---:|
| AA f0-forced 1.1 | A | 72.8295 | 13500 / 13500 / 13500 / 0 | 71.7408 / 0.8981 | 5.381 | 5.400 / 6.022 (13500) | 70.72 / 35.51 / 12.23 |
| AA f0-forced 1.1 | B | 74.0526 | 13500 / 13500 / 13500 / 0 | 72.9350 / 0.9318 | 5.472 | 5.513 / 6.108 (13500) | 65.24 / 36.18 / 13.37 |
| AA f0-forced 2.1 | B | 72.8391 | 13500 / 13500 / 13500 / 0 | 71.7439 / 0.9135 | 5.382 | 5.420 / 6.038 (13500) | 68.83 / 37.09 / 12.23 |
| AA f0-forced 2.1 | A | 73.1113 | 13500 / 13500 / 13500 / 0 | 72.0310 / 0.9024 | 5.402 | 5.430 / 6.046 (13500) | 71.51 / 37.07 / 12.19 |
| AA f0-forced 3.1 | A | 73.1849 | 13500 / 13500 / 13500 / 0 | 72.0772 / 0.9188 | 5.407 | 5.426 / 6.067 (13500) | 70.60 / 37.23 / 12.18 |
| AA f0-forced 3.1 | B | 74.5152 | 13500 / 13500 / 13500 / 0 | 73.3946 / 0.9276 | 5.505 | 5.547 / 6.143 (13500) | 69.61 / 37.19 / 11.96 |
| AA f0-forced 4.1 | B | 72.4741 | 13500 / 13500 / 13500 / 0 | 71.4034 / 0.8893 | 5.355 | 5.383 / 6.008 (13500) | 69.61 / 35.69 / 12.29 |
| AA f0-forced 4.1 | A | 73.3747 | 13500 / 13500 / 13500 / 0 | 72.2799 / 0.9049 | 5.421 | 5.452 / 6.077 (13500) | 68.64 / 35.66 / 13.49 |
| AA f0-forced 5.1 | A | 73.2329 | 13500 / 13500 / 13500 / 0 | 72.1582 / 0.8820 | 5.410 | 5.441 / 6.072 (13500) | 74.14 / 36.42 / 13.52 |
| AA f0-forced 5.1 | B | 73.5727 | 13500 / 13500 / 13500 / 0 | 72.4396 / 0.8993 | 5.433 | 5.462 / 6.067 (13500) | 72.51 / 37.19 / 13.46 |
| AB typing 1.1 | A | 60.1097 | 600 / 600 / 498 / 498 | 9.4780 / 0.6054 | 16.806 | 58.193 / 65.879 (497) | 101.14 / 49.02 / 16.43 |
| AB typing 1.1 | B | 60.1252 | 600 / 600 / 490 / 490 | 10.2795 / 0.6241 | 18.173 | 61.623 / 66.274 (489) | 86.02 / 48.99 / 14.79 |
| AB typing 1.2 | A | 60.1024 | 600 / 600 / 500 / 500 | 9.1514 / 0.6059 | 16.262 | 57.774 / 65.671 (500) | 81.42 / 48.11 / 16.44 |
| AB typing 1.2 | B | 60.1139 | 600 / 600 / 492 / 492 | 10.0129 / 0.5994 | 17.687 | 59.745 / 66.011 (491) | 76.20 / 48.85 / 16.43 |
| AB typing 2.1 | B | 60.0539 | 600 / 600 / 492 / 492 | 9.9291 / 0.6117 | 17.568 | 59.837 / 66.257 (491) | 79.77 / 48.13 / 16.45 |
| AB typing 2.1 | A | 60.1362 | 600 / 600 / 499 / 499 | 9.2750 / 0.6237 | 16.498 | 58.146 / 65.882 (498) | 80.92 / 48.08 / 16.43 |
| AB typing 3.1 | A | 60.0461 | 600 / 600 / 491 / 491 | 10.0199 / 0.5878 | 17.679 | 61.231 / 66.236 (490) | 96.98 / 48.17 / 16.46 |
| AB typing 3.1 | B | 60.1018 | 600 / 600 / 492 / 492 | 9.9319 / 0.5881 | 17.533 | 59.693 / 66.047 (491) | 91.25 / 48.01 / 14.79 |
| AB typing 4.1 | B | 60.0403 | 600 / 600 / 497 / 497 | 9.4541 / 0.6015 | 16.759 | 58.167 / 65.859 (496) | 85.04 / 48.69 / 14.81 |
| AB typing 4.1 | A | 60.0391 | 600 / 600 / 490 / 490 | 10.1444 / 0.5940 | 17.897 | 60.207 / 65.994 (489) | 80.54 / 48.88 / 14.81 |
| AB typing 5.1 | A | 60.0717 | 600 / 600 / 496 / 496 | 9.5905 / 0.5674 | 16.930 | 59.055 / 66.001 (495) | 98.52 / 47.62 / 14.80 |
| AB typing 5.1 | B | 60.1165 | 600 / 600 / 493 / 493 | 9.9511 / 0.5771 | 17.547 | 59.618 / 66.031 (492) | 82.46 / 48.46 / 14.79 |
| AB typing 5.2 | A | 60.0674 | 600 / 600 / 495 / 495 | 9.6555 / 0.5434 | 16.998 | 58.548 / 66.001 (494) | 112.97 / 47.94 / 14.81 |
| AB typing 5.2 | B | 60.0307 | 600 / 600 / 494 / 494 | 9.7580 / 0.5692 | 17.212 | 59.594 / 66.044 (493) | 95.47 / 48.89 / 14.81 |
| AB typing 5.3 | A | 60.0651 | 600 / 600 / 491 / 491 | 10.0762 / 0.5952 | 17.786 | 60.598 / 66.005 (490) | 78.10 / 48.97 / 16.45 |
| AB typing 5.3 | B | 60.0480 | 600 / 600 / 492 / 492 | 9.9596 / 0.5955 | 17.592 | 61.171 / 66.033 (491) | 78.55 / 49.10 / 16.45 |
| AB hover 1.1 | A | 60.0041 | 7200 / 5829 / 7199 / 7199 | 14.5054 / 4.0012 | 2.570 | 45.766 / 49.549 (5824) | 88.72 / 51.85 / 19.76 |
| AB hover 1.1 | B | 60.0092 | 7200 / 5838 / 7198 / 7198 | 14.4170 / 3.9923 | 2.557 | 45.764 / 49.594 (5833) | 90.25 / 51.86 / 19.75 |
| AB hover 2.1 | B | 60.0010 | 7200 / 5828 / 7198 / 7198 | 14.5303 / 3.9837 | 2.571 | 45.769 / 49.659 (5823) | 105.59 / 51.82 / 19.76 |
| AB hover 2.1 | A | 60.0013 | 7200 / 5834 / 7198 / 7197 | 14.6314 / 4.0044 | 2.588 | 45.767 / 49.641 (5828) | 103.36 / 51.40 / 19.76 |
| AB hover 3.1 | A | 60.0110 | 7200 / 5850 / 7198 / 7197 | 14.3761 / 4.0410 | 2.558 | 45.764 / 49.600 (5844) | 103.24 / 51.53 / 21.40 |
| AB hover 3.1 | B | 60.0065 | 7200 / 5832 / 7199 / 7198 | 14.5716 / 4.0111 | 2.581 | 45.763 / 49.655 (5826) | 94.95 / 51.65 / 19.76 |
| AB hover 4.1 | B | 60.0072 | 7200 / 5821 / 7198 / 7197 | 15.2686 / 4.1604 | 2.698 | 45.751 / 49.649 (5815) | 156.93 / 52.16 / 21.40 |
| AB hover 4.1 | A | 60.0007 | 7200 / 5827 / 7198 / 7198 | 14.8959 / 4.1104 | 2.640 | 45.756 / 49.619 (5823) | 159.14 / 51.80 / 23.05 |
| AB hover 4.4 | B | 60.0064 | 7200 / 5839 / 7198 / 7198 | 14.4444 / 3.9820 | 2.559 | 45.765 / 49.615 (5835) | 106.74 / 51.80 / 19.76 |
| AB hover 4.4 | A | 60.0039 | 7200 / 5842 / 7199 / 7198 | 14.3387 / 3.9614 | 2.542 | 45.764 / 49.618 (5839) | 93.96 / 51.60 / 19.75 |
| AB hover 5.1 | A | 60.0089 | 7200 / 5834 / 7199 / 7198 | 14.5683 / 3.9852 | 2.577 | 45.766 / 49.572 (5830) | 97.16 / 51.70 / 19.76 |
| AB hover 5.1 | B | 60.0071 | 7200 / 5818 / 7199 / 7198 | 14.4439 / 3.9878 | 2.560 | 45.756 / 49.638 (5813) | 94.42 / 51.91 / 19.75 |
| AB log 1.1 | A | 60.0306 | 600 / 575 / 575 / 575 | 2.1826 / 0.7031 | 4.810 | 47.535 / 49.526 (599) | 91.40 / 48.99 / 18.09 |
| AB log 1.1 | B | 60.0203 | 600 / 575 / 575 / 575 | 1.9803 / 0.6424 | 4.371 | 48.334 / 49.775 (599) | 104.77 / 48.62 / 16.45 |
| AB log 2.1 | B | 60.0192 | 600 / 575 / 575 / 575 | 2.2229 / 0.7196 | 4.904 | 47.513 / 49.707 (599) | 92.04 / 49.24 / 18.10 |
| AB log 2.1 | A | 60.0482 | 600 / 575 / 575 / 575 | 2.0918 / 0.6846 | 4.627 | 47.458 / 49.667 (599) | 119.79 / 48.97 / 16.45 |
| AB log 2.2 | B | 60.0419 | 600 / 575 / 575 / 575 | 2.2093 / 0.7125 | 4.870 | 45.738 / 49.531 (599) | 89.22 / 48.85 / 16.45 |
| AB log 2.2 | A | 60.0460 | 600 / 575 / 575 / 575 | 2.1525 / 0.6972 | 4.749 | 47.528 / 49.620 (599) | 94.47 / 48.93 / 16.45 |
| AB log 3.1 | A | 60.0523 | 600 / 575 / 575 / 575 | 2.1571 / 0.6938 | 4.751 | 47.323 / 49.688 (599) | 161.53 / 49.16 / 19.74 |
| AB log 3.1 | B | 60.0221 | 600 / 575 / 575 / 575 | 2.2022 / 0.7301 | 4.887 | 47.708 / 49.562 (599) | 92.42 / 49.68 / 18.10 |
| AB log 3.2 | A | 60.0400 | 600 / 575 / 575 / 575 | 2.1960 / 0.7155 | 4.853 | 47.846 / 49.593 (599) | 112.91 / 49.79 / 18.10 |
| AB log 3.2 | B | 60.0093 | 600 / 575 / 575 / 575 | 2.2293 / 0.7185 | 4.913 | 47.909 / 49.564 (599) | 94.30 / 50.14 / 16.46 |
| AB log 3.3 | A | 60.0204 | 600 / 575 / 575 / 575 | 2.2013 / 0.7224 | 4.873 | 47.716 / 49.467 (599) | 89.74 / 49.29 / 18.11 |
| AB log 3.3 | B | 60.0539 | 600 / 575 / 575 / 575 | 2.1828 / 0.7158 | 4.831 | 47.666 / 49.436 (599) | 87.69 / 49.51 / 18.09 |
| AB log 4.1 | B | 60.0303 | 600 / 575 / 575 / 575 | 2.2232 / 0.7073 | 4.884 | 45.742 / 49.481 (599) | 89.31 / 49.22 / 18.10 |
| AB log 4.1 | A | 60.0110 | 600 / 575 / 575 / 575 | 2.1870 / 0.7115 | 4.831 | 45.726 / 49.383 (599) | 91.85 / 49.28 / 16.46 |
| AB log 5.1 | A | 60.0322 | 600 / 575 / 575 / 575 | 1.8910 / 0.6231 | 4.190 | 46.396 / 49.802 (599) | 119.51 / 47.71 / 16.45 |
| AB log 5.1 | B | 60.0414 | 600 / 575 / 575 / 575 | 2.0942 / 0.6832 | 4.629 | 47.381 / 49.593 (599) | 112.62 / 48.90 / 18.09 |
| AB drag 1.1 | A | 60.0072 | 7200 / 5815 / 7200 / 7199 | 6.7302 / 4.6785 | 1.585 | 45.756 / 49.422 (5810) | 92.23 / 51.53 / 19.76 |
| AB drag 1.1 | B | 60.0095 | 7200 / 5824 / 7200 / 7199 | 6.6635 / 4.6598 | 1.573 | 45.778 / 49.421 (5820) | 88.89 / 51.65 / 18.11 |
| AB drag 2.1 | B | 60.0004 | 7200 / 5821 / 7199 / 7199 | 6.8264 / 4.7222 | 1.604 | 45.756 / 49.418 (5816) | 90.92 / 51.70 / 19.76 |
| AB drag 2.1 | A | 60.0064 | 7200 / 5816 / 7200 / 7200 | 6.7833 / 4.7008 | 1.595 | 45.786 / 49.418 (5807) | 87.64 / 51.66 / 19.75 |
| AB drag 3.1 | A | 60.0044 | 7200 / 5820 / 7199 / 7198 | 6.9882 / 4.9250 | 1.655 | 45.766 / 49.411 (5816) | 91.74 / 52.37 / 18.11 |
| AB drag 3.1 | B | 60.0020 | 7200 / 5806 / 7199 / 7198 | 7.0464 / 4.9790 | 1.670 | 45.784 / 49.400 (5802) | 91.44 / 52.18 / 19.75 |
| AB drag 4.1 | B | 60.0054 | 7200 / 5810 / 7199 / 7199 | 6.8022 / 4.6893 | 1.596 | 45.768 / 49.418 (5804) | 110.82 / 51.51 / 19.75 |
| AB drag 4.1 | A | 60.0056 | 7200 / 5841 / 7199 / 7199 | 6.6540 / 4.6063 | 1.564 | 45.770 / 49.424 (5834) | 90.36 / 51.23 / 19.76 |
| AB drag 4.2 | B | 60.0061 | 7200 / 5830 / 7200 / 7200 | 6.5520 / 4.5220 | 1.538 | 45.769 / 49.427 (5823) | 95.93 / 51.20 / 19.75 |
| AB drag 4.2 | A | 60.0071 | 7200 / 5822 / 7200 / 7199 | 6.8041 / 4.7188 | 1.600 | 45.758 / 49.421 (5819) | 88.11 / 51.26 / 19.75 |
| AB drag 5.1 | A | 60.0034 | 7200 / 5809 / 7200 / 7199 | 6.7544 / 4.6940 | 1.590 | 45.783 / 49.420 (5804) | 92.27 / 51.30 / 19.76 |
| AB drag 5.1 | B | 60.0090 | 7200 / 5822 / 7200 / 7200 | 6.6938 / 4.6479 | 1.575 | 45.759 / 49.423 (5815) | 92.62 / 51.41 / 19.75 |
| AB idle 1.1 | A | 60.3269 | 0 / 115 / 115 / 115 | 0.2637 / 0.1411 | — | — / — (0) | 114.13 / 48.59 / 18.01 |
| AB idle 1.1 | B | 60.3604 | 0 / 115 / 115 / 115 | 0.2843 / 0.1509 | — | — / — (0) | 90.40 / 48.99 / 16.37 |
| AB idle 1.2 | A | 60.3613 | 0 / 115 / 115 / 115 | 0.2892 / 0.1532 | — | — / — (0) | 106.83 / 49.16 / 18.00 |
| AB idle 1.2 | B | 60.3477 | 0 / 115 / 115 / 115 | 0.2916 / 0.1515 | — | — / — (0) | 98.56 / 49.58 / 16.37 |
| AB idle 2.1 | B | 60.3479 | 0 / 115 / 115 / 115 | 0.2902 / 0.1515 | — | — / — (0) | 94.94 / 48.57 / 18.00 |
| AB idle 2.1 | A | 60.3644 | 0 / 115 / 115 / 115 | 0.2875 / 0.1547 | — | — / — (0) | 90.09 / 48.81 / 16.36 |
| AB idle 3.1 | A | 60.3602 | 0 / 115 / 115 / 115 | 0.2868 / 0.1524 | — | — / — (0) | 95.42 / 49.60 / 16.36 |
| AB idle 3.1 | B | 60.2949 | 0 / 115 / 115 / 115 | 0.2937 / 0.1555 | — | — / — (0) | 114.14 / 49.57 / 18.02 |
| AB idle 3.2 | A | 60.3416 | 0 / 115 / 115 / 115 | 0.2843 / 0.1483 | — | — / — (0) | 90.42 / 48.98 / 16.37 |
| AB idle 3.2 | B | 60.3441 | 0 / 115 / 115 / 115 | 0.2817 / 0.1479 | — | — / — (0) | 85.66 / 48.92 / 18.01 |
| AB idle 4.1 | B | 60.3633 | 0 / 115 / 115 / 115 | 0.2885 / 0.1552 | — | — / — (0) | 90.27 / 49.04 / 18.00 |
| AB idle 4.1 | A | 60.3684 | 0 / 115 / 115 / 115 | 0.2898 / 0.1509 | — | — / — (0) | 89.75 / 49.15 / 18.00 |
| AB idle 5.1 | A | 60.3375 | 0 / 115 / 115 / 115 | 0.2893 / 0.1531 | — | — / — (0) | 101.11 / 49.19 / 16.37 |
| AB idle 5.1 | B | 60.3599 | 0 / 115 / 115 / 115 | 0.2910 / 0.1574 | — | — / — (0) | 109.01 / 49.13 / 16.37 |
| AB f0-scroll 1.1 | A | 87.7100 | 330900 / 330900 / 330900 / 0 | 87.0277 / 0.4145 | 0.264 | 0.258 / 0.400 (330900) | 147.98 / 31.09 / 13.57 |
| AB f0-scroll 1.1 | B | 87.6877 | 330900 / 330900 / 330900 / 0 | 86.9744 / 0.4579 | 0.264 | 0.260 / 0.402 (330900) | 147.88 / 31.53 / 14.70 |

Top five background processes during the first 10 s sample, in percent of one core.

- Google Chrome Helper (Aperitif) (PID 40729), 36.00%
- Codex (Aperitif) (PID 63244), 16.71%
- Codex (Aperitif Renderer) (PID 63259), 12.83%
- Google Chrome Helper (Aperitif Renderer) (PID 69847), 6.86%
- com.apple.DriverKit-AppleBCMWLAN (PID 768), 0.90%
