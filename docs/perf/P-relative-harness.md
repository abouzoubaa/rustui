# Stage P relative benchmark harness

P1 is integrated. The historical P1 run establishes no CPU speedup. Its F0 background and system-service readings are withdrawn for performance comparisons. For example, the first F0 idle control recorded a 19.145 ms host interval, 409.09% host busy, 5,223.35% WindowServer and 0.00% residual background. The 60 draws themselves consumed 0.990 ms of process CPU in total.

## What went wrong

The start boundary ran `top` before reading the host clock. The end boundary read that clock before starting another `top`. Both long-running services had cumulative times displayed in whole seconds. One displayed second divided by 19.145 ms yields 5,223%. Clamping a negative residual to zero disguised the inconsistency. The F0 load interval also included fixture setup, while the app CPU numerator covered only the short inner loop.

## Replacement

The Lab and F0 capture their own user and system CPU with `getrusage(RUSAGE_SELF)`. Their optional boundary helper blocks on a pipe throughout the workload. On this Mac direct libproc reads of WindowServer and PID 0 return EPERM. The helper reads the native process table for cumulative CPU, PID, start time and executable. It reads PID 0 through the system copy of `top` and identifies that task by boot-session UUID. Each source has two monotonic timestamps and a recorded scan width. The kernel scan sits outside the host and process boundaries. WindowServer CPU resolves to 0.01 s. Kernel CPU can resolve to only 1 s, equivalent to 1.67 percentage points over 60 s.

Background is host busy minus app, WindowServer and kernel_task, in percent of one core. The sampler checks host counter continuity, identity, capacity, per-PID monotonicity, app CPU against its process-table delta, and the residual against surviving background processes. The host residual includes exited processes. Missing, negative, physically impossible or inconsistent samples are rejected with a reason. A genuine measured zero is possible. Raw counter endpoints, scan widths and clocks are retained with each sample.

F0 runs one fixture and one warmup batch before measuring. Each arm runs the same fixed number of batches, sized from pilots of both binaries. Scroll alternates ±84 px over 5,000 rows. Typing repeats 100 inserts and 100 backspaces in a 10,000-line editor to restore the same starting text each batch. Idle draws the same 60 panels and forced redraw updates 1,000 rows. Each operation makes one explicit headless draw. Physical presents are zero. Reported F0 latency is elapsed dispatch-through-draw time, separate from process CPU. G0 runs its deterministic scripted input stream after normal warmup for 60 s. Actual draw, attempted present, completed GPU frame and input-to-displayed-version samples are counted separately.

The initial control uses the **same frozen executable twice** for F0 forced redraw, where the old sampler could not distinguish service CPU from rounding. Five adjacent matched pairs alternate AB, BA, AB, BA, AB. The P1 rerun then uses the pre-P1 and integrated binaries in the same order. Every pair checks the display mode, warmup, inputs, completed work and thermal state. Each arm must measure at least 60 s. The load ceiling is 150% of one core per arm, with at most 15 percentage points between arms. The initial A/A capture records a 10 s background sample before measuring both arms. A rejected attempt waits 60 s. Subsequent trials screen background before launch. After three retries of a slot, the experiment stops. Five qualified pairs are required for a verdict. A repeatable directional effect on identical binaries stops the P1 comparison. The primary metric is process CPU per attempted present (per draw for F0). Each arm also reports CPU per completed operation, where applicable.

## Reproducing the comparison

Prepare two worktrees at the revisions to compare. For historical revisions, apply the same harness-only changes to both, including the F0 bench target, development dependency and the Lab's boundary instrumentation. Freeze the binaries before starting a measurement. Use absolute paths to new output directories. Run from the harness checkout on the measurement Mac.

```sh
scripts/perf/freeze_relative.sh "$BEFORE_WORKTREE" "$OUTPUT/before"
scripts/perf/freeze_relative.sh "$AFTER_WORKTREE" "$OUTPUT/after"
python3 scripts/perf/run_relative.py "$OUTPUT/before" "$OUTPUT/after" "$OUTPUT/pairs"
python3 scripts/perf/report_relative.py "$OUTPUT/pairs"
```

The runner checks compiler and harness fingerprints across builds and binary SHA-256 before and after the experiment. Both arms use the same Lab switches, with damage off, buffered logs and input-latency diagnostics. The headless arm writes one timing record after the loop. Pair JSON retains both arms, sample counts, rejected trials, WindowServer, kernel_task and thermal evidence. The Markdown summary reports individual paired changes, medians, extrema and range.
