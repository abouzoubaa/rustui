# Stage P measurement rules

Owner rule, 2026-11-21. Applies to PX-3 and all Stage P tickets. PX-1 also has its explicit observer-overhead requirement: phase profiling enabled must stay within 5% of phase profiling disabled across five paired captures.

## Stage P relative comparisons from 29 November 2026

Compare the shipping profile in both frozen executables. It defaults to on for macOS. The harness explicitly records `RUSTUI_G5_PROFILE=1`, with display sync on and damage off. Record a SHA-256 fingerprint of the complete effective `RUSTUI_*` and `GPUI_FAST_*` environment in each arm. Compare the fingerprints after excluding only the recorded treatment switch and arm-specific output path. A/A uses the same executable and treatment in both arms.

For each comparison, run one unscored 20-second warmup per distinct binary and configuration. A/A shares a warmup because both labels run the identical executable with identical settings. Measure ten adjacent pairs of 20-second blocks. Slots 1, 3, 5, 7 and 9 run A then B. Even slots run B then A. Keep setup, app startup and log flushing outside the timed window.

Measure background CPU across each timed block. Exclude the measured app, the runner and its sampler, Codex/ChatGPT and their shells and agents, WindowServer and kernel_task. Report WindowServer and kernel_task separately and save the top five included processes for every block. Both readings must be ≤30% of one core and differ by ≤5 percentage points. Keep raw readings and reasons for rejection. After the ten slots, rerun each rejected pair once, in its original order, with two fresh blocks. Only qualified slots count, at most once each. Never retry a qualified pair because of its measured performance.

Run the identical-binary A/A control with the same schedule before A/B. At least eight slots must qualify and every qualified change in retired instructions per operation must be within ±3%, inclusive. If the control misses either condition, stop before A/B. The P1 harness (scripts/perf/run_relative.py) reproduces the historical long-window experiment. New comparisons use scripts/perf/paired_blocks.py. The P1b test-runner trial retains its original protocol.

Keep screen recording off during CPU comparisons. For motion, join synchronized Metal presentation timestamps to the position drawn and its native input. Report process user + system CPU per attempted present and per second. Run the ScreenCaptureKit correctness check separately.

### Release build-setting comparisons

Use process CPU seconds per measured second as the deciding metric for compiler and linker setting comparisons. Use the measured process's `getrusage(RUSAGE_SELF)` user plus system delta and divide by the corresponding monotonic interval. Compiler settings can legitimately change the instruction mix. Record retired instructions, cycles, energy, CPU per built frame, and native input-to-presentedTime where applicable.

Run a separate identical-binary A/A control for each workload using CPU seconds per second. Require at least eight qualified pairs and every qualified change within ±3%, inclusive. Skip that workload's A/B comparison if the control is inconclusive. Keep the same interleaved blocks, one retry per rejected pair, load exclusions and thermal checks. Use the same app, input and telemetry flags in both arms. For idle, use one committed caret frame as the operation for instruction, cycle and energy denominators. Input latency is inapplicable in that workload.

## Headless internal-efficiency comparisons

These measurements cover application CPU work. Keep the shipping G5 profile on and damage off. Run single-process plain release executables on the deterministic headless Lab fixture, using the same starting state in every iteration and arm. Use at least 2,000 iterations per path, in batches of 100. Restore starting state outside each timed interval. Report wall time per iteration (minimum, nearest-rank p10, median and nearest-rank p95). For each batch sum the user and system `getrusage(RUSAGE_SELF)` deltas from the measured operation intervals and divide by 100. Report the median of the batch values. Run the counting-allocator build separately to record exact allocations and requested bytes for each iteration.

First run the identical-binary A/A control. It qualifies as NEUTRAL if both median CPU/op and p10 wall time change by at most ±3%. A workload with an inconclusive control does not advance to A/B. Use three matched A/B runs in AB, BA, AB order. Use identical metric definitions and count each change as `(B − A) / A × 100`. GAIN requires both metrics to improve by at least 3% in all three runs. This protocol supports no conclusion about screen smoothness, input-to-display latency or battery use.

### Warm-batch typing

Use the fresh-context `typing` mode as the reference for harness runtime. The opt-in `typing-warm` workload opens the 10,000-line document once per 200-key batch and replays the same P3a key sequence from the same starting state in every batch and arm. Run at least ten complete batches. The warm batch's setup, warmup, verification and teardown occur outside the key timers.

Report two measurements per key. Immediate covers input dispatch through the first observed frame containing the current editor revision. Total continues through all runnable parsing, highlighting and observer work from that key. Compute per-key process CPU as user plus system time. For each timer, report median batch CPU/key and nearest-rank p10 of per-key wall time. Both measurements must qualify on identical-binary A/A within ±3% before A/B. Keep the existing alternating A/B order and gain criteria.

Run the allocation and P3a validity check on the separate counting build. Require per-key work-count parity, correct final text and scene for each batch, stable allocator-request counts and bytes across batches, and no more than 2 MB live Rust heap growth over ten batches. Compare full process runtime with fresh-context typing for the same number of measured keys. The warm harness target is at least 3×. See [the warm-batch guide](P4-3a-warm-bench.md) for commands.

### Local P3b timing budgets

Run `scripts/check.sh --perf` for the timing gate. The normal check and source CI retain the deterministic [P3a work-count budgets](P3a-budgets.md). P3b is local because shared CI machines have variable timing. It measures application CPU work and wall time in a headless fixture.

The gate uses a single plain release build with the pinned compiler, the shipping G5 profile, damage off and the shipping default for each editor switch. It starts with two adjacent identical-binary arms for each workload. Each arm runs 2,000 realistic typing keys, scroll steps and log appends, and 100 independently warmed keys per rare edit. Keep builds and other work outside the paired windows. Use median batch process CPU/op (user plus system) and nearest-rank p10 wall/op. Use 200-key batches for realistic typing, 10-sample groups for isolated edits and 100-operation batches for scroll and log.

Every A/A change must be within ±3% in both metrics. The gate reports both arms and retries unstable timing rows once. A qualified ceiling failure ends the run immediately, including when a different row is unstable. A second unstable control reports **INCONCLUSIVE**. An uncalibrated machine skips the gate. Only an explicit **PASS** counts as timing evidence. With neutral A/A, compare the median of the two arm results to the ceilings in `perf/timing-budgets.toml`. A ceiling exceeded on a qualified measurement is **REGRESSION**. Calibration uses five independent launches of the same approved release executable on the reference machine. Each launch runs complete identical-binary A/A pairs. Both metrics in all rows must qualify. Replace an unstable calibration launch at most once as a complete run and report both attempts. If fewer than five runs qualify, publish the control results and keep the current ceilings. For each of the 28 metrics, use one midpoint per qualified run. The baseline is the median of those five midpoints. The between-run spread is their maximum minus their minimum, in ms/op. The margin is the larger of the existing A/A-derived allowance and 1.5 times that spread. The ceiling is baseline plus margin. Preserve earlier ceilings as commented references. A sixth, independent gate run uses the frozen ceilings. A qualified failure is an open timing finding and receives no retry. A different host, macOS build, pinned compiler or power state prints **uncalibrated** without running the benchmark. See [P3b timing budgets](P3b-timing-budgets.md) for the full reference table.

## Profiling captures

For the six P2-0 diagnostic captures, attribute CPU samples only to the RustUI Lab PID during its measured window. Before each capture, launch the frozen executable and allow at least 60 seconds for the macOS first-launch check, then take the starting load sample. Record 10-second background CPU samples and the top five background processes immediately before and after each capture, along with whole-window load and thermal status. Use the same CPU exclusions and one-core units as the paired runner.

Label a capture **loaded** if any background reading exceeds 10%. Reject it for machine conditions if any reading exceeds 200% of one core or macOS reports thermal or performance throttling. Exactly 200% qualifies as loaded. Workload, CPU-accounting and profile-integrity checks still apply. Paired comparisons use the separate 30% ceiling and 5-point balance rule above.

## Method

Use frozen release builds and the short-block schedule above. Keep damage off and use buffered logging with identical logging flags in both arms. Do not compile, profile, or run other loads during timing.

At both Mach boundaries, read the measured process’s cumulative retired instructions and cycles with `proc_pid_rusage` (`ri_instructions` and `ri_cycles`, V4 or later). Prefer V6 and read `ri_energy_nj` where available. Use the same version and PID at both boundaries. Store the raw integer snapshots and subtract before division. Missing, failed or non-increasing instruction/cycle readings are an error. If V6 is unsupported, explicitly record V4 and the reason energy is unavailable. Two zero V6 energy readings on a busy block are recorded as unavailable. Never substitute time or cycles for instructions.

The deciding metric is **retired instructions per workload operation**. For P2-3b, an operation is one posted native drag move or wheel step, with exactly 2,400 per block. This denominator stays fixed when coalescing changes the number of frames. Divide cycles, energy (nJ) and process user + system CPU time (`getrusage(RUSAGE_SELF)`) by the same count. Report CPU time per attempted present and per second as additional diagnostics. For regular motion, the separate `p2-motion-feeder` process generates the script, waits for each absolute deadline and spins for the final 1.5 ms. Charge only the Lab process for instructions, energy and user + system CPU. The blocking adapter that posts to the local AppKit event queue stays in that measurement. Verify the helper PID, parent, start identity and executable at both boundaries, record its own CPU separately, and exclude it as part of the harness when qualifying load. Historical P2-3 captures include the spin inside Lab. Exclude startup, warmup, cleanup and the exit log flush.

For each qualified pair, calculate `(B − A) / A × 100` on instructions per operation. Negative means fewer instructions. Report both arm medians, all qualified changes, and their median, minimum, maximum and spread. Use unrounded values for verdicts. Compare the paired spreads for instructions, cycles, energy and CPU time on the identical-binary control.

### External input driver control, 30 November 2026

One identical-binary regular drag control qualified six of ten slots (1, 2, 4, 6, 7, 9). All six instruction changes per move were within ±3% (−0.57%, −0.21%, +0.80%, −0.39%, +0.29%, +0.01%). The result is **INCONCLUSIVE** because eight qualified slots are required. Each lost slot exhausted its single permitted retry on background load or imbalance. Screen recording was off. The helper contributed a median 0.0223 CPU s/s across the twelve qualified arms (range 0.0130–0.0300), accounted separately from Lab. The receiving adapter still costs Lab CPU.

| Within-pair metric | Final P2-3 in-process control, 4/10, min to max | Width (points) | External control, 6/10, min to max | Width (points) |
|---|---:|---:|---:|---:|
| Lab process CPU s/s | −9.48% to +3.85% | 13.33 | −2.13% to +1.58% | 3.71 |
| Lab process energy J/s | −18.36% to −4.40% | 13.96 | −7.45% to +7.64% | 15.09 |
| Lab process CPU ms/built frame | −9.43% to +6.71% | 16.14 | −2.41% to +1.53% | 3.94 |
| Retired instructions/move | −16.63% to +1.96% | 18.59 | −0.57% to +0.80% | 1.37 |

CPU time and instruction spreads narrowed in these two controls. Energy spread increased slightly. These are independent A/A sessions with different qualified slots. They do not measure a product performance change. The control-only entry point is `python3 scripts/perf/run_p2_refresh_slots.py <frozen-tools> <new-output-dir> control`.


PX-1's observer proof necessarily compares `RUSTUI_FRAME_PROFILE=0` versus `1`, with `RUSTUI_FRAME_LOG=buffered` in both arms. That required phase-flag comparison is separate from the general candidate rule of keeping logging flags identical. Apply the owner verdict thresholds to its process-CPU changes as well as reporting the explicit 5% observer limit.

## Verdict per scene

| Verdict | Rule on the qualified changes (8–10 of 10 slots) |
|---|---|
| GAIN | All ≤ −3% |
| REGRESSION | All > +3% |
| NEUTRAL | All within −3% … +3%, inclusive |
| INCONCLUSIVE | Fewer than eight qualified slots or any other combination |

A ticket is kept if `scripts/check.sh` is green and no affected scene is REGRESSION. Report verdicts as measured; NEUTRAL and INCONCLUSIVE are never called a gain.

Also report draw + present elapsed CPU-phase milliseconds per attempted present, key/mouse/append-to-screen median and p95 delay once PX-2 is available, and frames over 8.3 ms. These diagnostics do not change the verdict. PX-2 uses `MTLDrawable.presentedTime`, not submission time; unavailable screen-delay metrics must be identified as not measured.

The historical Stage G CPU gate uses elapsed draw + present time. Stage P short-block comparisons use the instruction verdict above except for release build settings, which use process CPU time per second.

## G5 latency track

Owner target: **“first eligible refresh” = zero refreshes missed between GPU completion and `presentedTime` beyond the fixed floor measured by the controls.** Keep damage off, use buffered logging, and keep every new behavior switch off by default.

Every latency report includes input → `presentedTime` median/p95/max; GPU-complete → presented median; missed refreshes median/p95 against the control floor; distinct versions shown per second; frames rendered but never shown; `nextDrawable` calls over 1 ms; and the display's observed refresh cadence. Report actual display-link timestamps/cadence separately from a screen's advertised maximum. Missing data is NOT MEASURED, never zero. GPU end time and completion-handler arrival are different timestamps and must remain distinct.

Use five matched off/on captures in the same alternating order and measured-window method above. Process CPU verdicts use the P rule. No latency improvement claim without `MTLDrawable.presentedTime`; a submit timestamp or callback opportunity is not a display endpoint. The AppKit control uses a decoded on-screen version marker and WindowServer frame display time because NSTextView has no Metal drawable; label that endpoint explicitly.

Establish and disclose the control floor before assessing missed refreshes. Keep the standalone immediate Metal control, fullscreen Direct control (confirmed by Metal HUD), and observed AppKit control separate. An unavailable Direct confirmation or unstable/unmeasured floor cannot be replaced by a guessed refresh count. Compare sparse ~10 keys/s and fast ~30 keys/s. G5-1 requires windowed median within one refresh of the standalone Metal control and p95 within two, zero lost edits and monotonic shown versions. Owner acquisition gate (2026-11-22): **no nextDrawable call > 2 ms (¼ refresh at 120 Hz) inside measured windows; all >1 ms calls listed with path, in-flight count and time since detach**. Keep warmup and measured-window counts separate. The >1 ms acquisition count remains mandatory alongside all acquisition durations; a capacity counter alone is not proof that the blocking `nextDrawable` API cannot wait.


## Machine setup

Owner-authorized setup, 2026-11-22, for this macOS measurement host. The following **107 existing RustUI build/cache/capture folders** each contain an empty `.metadata_never_index` marker, and native `tmutil isexcluded` reports every folder excluded. No sudo was used. Parent target/cache exclusions cover their descendants, including future output folders.

Exact folders configured:

```text
/Users/Abium/.cache/rustui-p0-20261121-target
/Users/Abium/.cache/rustui-target
/Users/Abium/.cache/rustui-target-f0-10-gpui-fast
/Users/Abium/.cache/rustui-target-f0-10-gpui-pre
/Users/Abium/.cache/rustui-target-f0-13-fast
/Users/Abium/.cache/rustui-target-f0-check-tree
/Users/Abium/.cache/rustui-target-f0-debug-tree
/Users/Abium/.cache/rustui-target-f0-disabled-family
/Users/Abium/.cache/rustui-target-f0-fast-check-disabledjson
/Users/Abium/.cache/rustui-target-f0-graph-glyph-fix
/Users/Abium/.cache/rustui-target-f0diag
/Users/Abium/.cache/rustui-target-f0diag-postpatch
/Users/Abium/.cache/rustui-target-fixture-kit09
/Users/Abium/.cache/rustui-target-fixture-kit8
/Users/Abium/.cache/rustui-target-fixture-kit9
/Users/Abium/.cache/rustui-target-r1
/Users/Abium/.cache/rustui-target/f0-13-captures
/Users/Abium/.cache/rustui-target/f0-13-captures/fast-after-collection.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/fast-after-editor.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/fast-after-grid.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/fast-after-keyed.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/fast-after-list.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/fast-before-collection-native1.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/fast-before-collection-native2.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/fast-before-collection-oracle.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/fast-before-collection-oracle2.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/fast-before-editor-oracle-v2.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/fast-before-grid-oracle-v2.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/fast-before-keyed-oracle-v2.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/fast-before-list-oracle-v2.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/fast-before-list-oracle.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/pre-before-collection-oracle.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/pre-before-editor-oracle-v2.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/pre-before-keyed-oracle-v2.pixels
/Users/Abium/.cache/rustui-target/f0-13-captures/pre-before-list-oracle.pixels
/Users/Abium/.cache/rustui-target/f0-14
/Users/Abium/.cache/rustui-target/f0-14/editor-applied-controlled.pixels
/Users/Abium/.cache/rustui-target/f0-14/editor-applied-pixel.pixels
/Users/Abium/.cache/rustui-target/f0-14/final-collection-pixel.pixels
/Users/Abium/.cache/rustui-target/f0-14/final-editor-pixel.pixels
/Users/Abium/.cache/rustui-target/f0-14/final-grid-pixel.pixels
/Users/Abium/.cache/rustui-target/f0-14/final-keyed-pixel.pixels
/Users/Abium/.cache/rustui-target/f0-14/finish-keyed-pixel.pixels
/Users/Abium/.cache/rustui-target/f0-14/finish-list-pixel.pixels
/Users/Abium/.cache/rustui-target/f0-14/grid-bounce-aware.pixels
/Users/Abium/.cache/rustui-target/f0-14/official-collection-pixel.pixels
/Users/Abium/.cache/rustui-target/f0-14/official-editor-pixel.pixels
/Users/Abium/.cache/rustui-target/f0-14/official-grid-pixel.pixels
/Users/Abium/.cache/rustui-target/f0-14/official-keyed-pixel.pixels
/Users/Abium/.cache/rustui-target/f0-14/official-list-pixel.pixels
/Users/Abium/.cache/rustui-target/f0-14/resume-editor-current-1.pixels
/Users/Abium/.cache/rustui-target/f0-14/resume-editor-current-2.pixels
/Users/Abium/.cache/rustui-target/f0-14/resume-editor-current-3.pixels
/Users/Abium/.cache/rustui-target/f0-14/resume-editor-reverted-1.pixels
/Users/Abium/.cache/rustui-target/f0-14/resume-editor-reverted-2.pixels
/Users/Abium/.cache/rustui-target/f0-14/resume-editor-reverted-3.pixels
/Users/Abium/.cache/rustui-target/f0-14/resume-keyed-pixel.pixels
/Users/Abium/.cache/rustui-target/f0-14/resume-list-pixel.pixels
/Users/Abium/.cache/rustui-target/fa-adoption
/Users/Abium/.cache/rustui-target/native-check
/Users/Abium/.codex/worktrees/4adc/rustui/target
/Users/Abium/.codex/worktrees/4adc/rustui/target/headstart/evidence
/Users/Abium/.codex/worktrees/6390/rustui/target
/Users/Abium/.codex/worktrees/6390/rustui/target/headstart/evidence
/Users/Abium/.codex/worktrees/6390/rustui/target/headstart/verification
/Users/Abium/.codex/worktrees/7ee6/rustui/target
/Users/Abium/.codex/worktrees/7ee6/rustui/target/headstart/evidence
/Users/Abium/.codex/worktrees/7ee6/rustui/target/headstart/verification
/Users/Abium/.codex/worktrees/8c17/rustui/target
/Users/Abium/.codex/worktrees/b76c/rustui/target
/Users/Abium/.codex/worktrees/b76c/rustui/target/headstart/evidence
/Users/Abium/.codex/worktrees/b76c/rustui/target/headstart/verification
/Users/Abium/.codex/worktrees/c611/rustui/target
/Users/Abium/.codex/worktrees/c611/rustui/target/headstart/evidence
/Users/Abium/.codex/worktrees/c611/rustui/target/headstart/verification
/Users/Abium/.codex/worktrees/m1291-p3e-manifest/rustui/target
/Users/Abium/.codex/worktrees/m781-font-assertions/rustui/target
/Users/Abium/.codex/worktrees/rustui-production-consolidation/rustui/target
/Users/Abium/.codex/worktrees/rustui-production-consolidation/rustui/target/headstart/evidence
/Users/Abium/.codex/worktrees/rustui-production-consolidation/rustui/target/headstart/performance
/Users/Abium/.codex/worktrees/rustui-production-consolidation/rustui/target/headstart/verification
/Users/Abium/.codex/worktrees/session-coordination/rustui/target
/Users/Abium/.codex/worktrees/stage3-m1215-hover-exit/rustui/target
/Users/Abium/.codex/worktrees/t11c-review-validation/rustui/target
/Users/Abium/.codex/worktrees/t11c-validation/rustui/target
/Users/Abium/Developer/rustui-p0/target
/Users/Abium/Developer/rustui-p0/target/headstart/g5-1
/Users/Abium/Developer/rustui-p0/target/headstart/g5-1/machine-setup
/Users/Abium/Developer/rustui-p0/target/headstart/g5-1/machine-setup/pairs-hold
/Users/Abium/Developer/rustui-p0/target/headstart/g5-1/machine-setup/pairs-screen
/Users/Abium/Developer/rustui-p0/target/headstart/g5-1/machine-setup/window
/Users/Abium/Developer/rustui-p0/target/headstart/p0
/Users/Abium/Developer/rustui-p0/target/headstart/performance
/Users/Abium/Developer/rustui-p0/target/headstart/performance/p0/log-allocations.trace
/Users/Abium/Developer/rustui-p0/target/headstart/px3
/Users/Abium/Developer/rustui-p0/target/headstart/px3b
/Users/Abium/Developer/rustui-p0/target/headstart/px4
/Users/Abium/Developer/rustui-px1/target
/Users/Abium/Developer/rustui-px1/target/headstart/performance
/Users/Abium/Developer/rustui-px1/target/headstart/px1
/Users/Abium/Developer/rustui-px1/target/headstart/px2
/Users/Abium/Developer/rustui/target
/Users/Abium/Developer/rustui/target/headstart/evidence
/Users/Abium/Developer/rustui/target/headstart/performance
/Users/Abium/Developer/rustui/target/headstart/px1
/Users/Abium/Developer/rustui/target/headstart/stage-g
/Users/Abium/Developer/rustui/target/headstart/verification
```

To undo an entry, delete its marker and remove its Time Machine exclusion; repeat for each configured folder:

```sh
folder='/Users/Abium/.cache/rustui-target'
rm "$folder/.metadata_never_index"
tmutil removeexclusion "$folder"
tmutil isexcluded "$folder"
```

Inherited or system Time Machine policy can still apply after a local exclusion is removed. The marker records the requested Spotlight setup; its presence alone is not a measured CPU improvement. Load is sampled again after setup.

### Capture retention

Cleanup uses a strict 72-hour cutoff and a committed report covering the capture. Compiled artifacts and tracked source/report files are retained. The path and size must be listed before deletion. Raw output with missing summary/provenance is retained.


### Temporary loaded-machine protocol

For current captures use the Stage P relative comparison rule above, including its process exclusions, separate WindowServer and kernel_task readings, and **30% of one core** limit with a 5-point balance requirement. Save the top five included background processes over each timed block.

For this owner-authorized G5-1 attempt only: wait up to 30 minutes, sampling every 60 seconds. If no sample reaches 10%, captures may proceed with **`RUSTUI_G5_BACKGROUND_LIMIT=25`** only while accepted start/end checks remain at or below 25%. Above 25%, stop and report. This opt-in does not change the default or the paired P verdict thresholds.

Every capture under that opt-in retains its measured background percentages and is labeled **“measured on a loaded machine (X% background)”**, with actual start/end values. The same build, five matched alternating pairs, normal warmup, 60-second window, damage-off and buffered-logging requirements still apply. Required latency and CPU diagnostics and the G5-1 merge/stop criteria remain unchanged. Restore all owner workloads temporarily stopped for measurement at the end.



### Owner-authorized G5-1 CPU-gate bypass

On November 22 the owner explicitly authorized bypassing the 10% background constraint for the G5-1 finish captures. `RUSTUI_G5_BACKGROUND_LIMIT=none` opts into that bypass for this run; the default remains 10%. It disables CPU-threshold rejection only: missing or inconsistent load samples still fail, and both start/end load plus the top five processes remain recorded. Each capture also saves the requested raw `top -l 1` summary. Every bypass result is labeled **measured on a loaded machine**, with actual background percentages. No app or system service is stopped for this exception.

The five alternating matched pairs, release build, 60-second measured windows after warmup, damage off, buffered logging, P-rule CPU verdict, presentedTime and ScreenCaptureKit endpoints, lost-edit proof, nextDrawable >1 ms reporting, and all G5-1 acceptance targets remain unchanged. The updated macOS build and standalone Metal control floor are recorded separately from older OS cohorts. The earlier 25% exception is not substituted for this explicit bypass.

The owner accepted G5-1 on November 22 under the revised measured-window 2 ms acquisition gate. The former 1 ms gate failed (18/27,025 calls; 16 warmup and two measured; maximum 1.297 ms with spare tracked capacity). The accepted results were measured on a loaded machine under the explicit CPU-gate bypass. A quiet-machine confirmation is deferred. The old measurements and verdicts remain in the G5-1 report.
