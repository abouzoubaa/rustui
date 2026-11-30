# P4-1 · Fat LTO on Apple Silicon

## Target defaults

The pinned compiler was `rustc 1.98.0 (88d9e12ae 2026-08-18)`. For `aarch64-apple-darwin`, `rustc --print target-cpus` lists `native` as `apple-m1` on this Mac. The compiled target defaults independently show `target-cpu="apple-m1"` and triple `arm64-apple-macosx11.0.0` in LLVM IR. Adding `-C target-cpu=apple-m1` gave byte-identical probe IR, identical `--print cfg` output and identical `--print target-features` output. The explicit flag was dropped without running a workload comparison.

The compiler's enabled target features from `--print cfg` were `aes, crc, dit, dotprod, dpb, dpb2, fcma, fhm, flagm, fp16, frintts, jsconv, lor, lse, neon, paca, pacg, pan, pmuv3, ras, rcpc, rcpc2, rdm, sb, sha2, sha3, ssbs, vh`.

## Release experiment

A uses ThinLTO. B uses fat LTO. Both use one codegen unit, the same dependencies and the same native input helper. The build script sets release-only overrides. The frozen Lab has the motion playback fixture and buffered presentation timestamps. The production profile is enabled, display sync is on and damage is off. The counting allocator, work counters and screen recording are absent from the captures.

The external harness drives the first 200 keys from Lab's realistic Rust snippet and schedules 200 log appends per block. The existing separate feeder generates 2,400 regular native scroll or drag inputs per block. The focused caret needs no external input. Process CPU uses user plus system time divided by the time between the native boundary samples. Hardware counters use `proc_pid_rusage` at those boundaries. Latency ends at Metal presentedTime. It starts at native key-handler entry for typing, the feeder post timestamp for motion, and external append publication for log. Idle reports hardware counters per caret frame committed and input latency as not applicable. [Measurement rules](MEASUREMENT_RULES.md)

Each workload has one ThinLTO/ThinLTO control and gets a ThinLTO/fat comparison only when the control is NEUTRAL on CPU/s. The runner uses the shared interleaved 20-second schedule, retries rejected slots once and keeps at least eight qualified slots for a verdict. All timings use the same display configuration.

The build script creates empty experiment directories within the shared Cargo cache and removes them at exit. It keeps the frozen binaries and build logs in the specified output directory. The second time measures a warm dependency rebuild of the Lab crate and executable link after changing an unused compiler configuration flag. The release profile leaves Rust's incremental compilation disabled in both arms. Binary sizes are the frozen Lab executable alone.

## Reproduce

```sh
out="$PWD/target/headstart/p4-1-run"
./scripts/perf/build_p4_lto.sh "$out"
PYTHONPATH=scripts python3 scripts/perf/run_p4_lto.py "$out/A" "$out/B" "$out/blocks"
```

## Build results

| Release configuration | Lab bytes | Clean build, seconds | Warm Lab rebuild, seconds |
| --- | ---: | ---: | ---: |
| A · thin | 47,926,384 | 176.26 | 45.11 |
| B · fat | 42,250,816 | 307.93 | 189.39 |

## Matched controls

| Workload | Qualified slots | A/A CPU/s changes | Median change | Range and spread | Verdict |
| --- | ---: | --- | ---: | --- | --- |
| typing | 5/10 | +5.525%, -0.011%, -13.542%, +2.720%, -1.642% | -0.011% | -13.542% … +5.525% (19.066 points) | INCONCLUSIVE |
| scroll | 0/10 | — | — | — | INCONCLUSIVE |
| drag | 0/10 | — | — | — | INCONCLUSIVE |
| log | 0/10 | — | — | — | INCONCLUSIVE |
| idle | 0/10 | — | — | — | INCONCLUSIVE |

## Fat versus thin

| Workload | A/B qualified | Process CPU s/s | CPU ms/build | Instructions/op | Cycles/op | Energy nJ/op | Energy J/s | Presented latency median/p95, ms | CPU verdict |
| --- | ---: | --- | --- | --- | --- | --- | --- | --- | --- |
| typing | — | — | — | — | — | — | — | — | INCONCLUSIVE |
| scroll | — | — | — | — | — | — | — | — | INCONCLUSIVE |
| drag | — | — | — | — | — | — | — | — | INCONCLUSIVE |
| log | — | — | — | — | — | — | — | — | INCONCLUSIVE |
| idle | — | — | — | — | — | — | — | — | INCONCLUSIVE |

None of the five identical-binary controls was NEUTRAL, so no A/B capture was launched. CPU per built frame, hardware counters and latency below describe qualified ThinLTO control blocks only. Idle has no external input latency.

- Typing A/A medians were CPU s/s 0.07829 → 0.07828, CPU ms/build 4.290 → 4.289, instructions/op 7578804 → 7610062, cycles/op 13525590 → 13452755, energy nJ/op 1451853 → 1463513, energy J/s 0.01452 → 0.01464.
  Presented latency median 25.20 → 25.05 ms and p95 26.26 → 30.36 ms.
- Review found that both load-qualified log control pairs handled the final append after the CPU stop in one arm. Those pairs are invalid. The original log consumer could wake before publication and defer the append by one interval. The runner now retries the outstanding publication and rejects any append handled outside the CPU window. No fat LTO runtime comparison used the original log captures.

## Load and sample counts

The 10-second initial background sample was **17.86% of one core**. The five largest included contributors were WidgetRenderer_Activities (3.78%), DriverKit-AppleBCMWLAN (2.99%), wifianalyticsd (1.39%), airportd (0.80%) and AXVisualSupportAgent (0.60%). WindowServer (20.12%), kernel_task (9.57%) and the harness and Codex processes were accounted separately.

| Control | Recorded blocks, excluding warmup | Background min / median / max (% of one core) | WindowServer median (%) | kernel_task median (%) | Rejected pair attempts, ceiling only / balance only / both | Most frequent leading background process |
| --- | ---: | --- | ---: | ---: | ---: | --- |
| typing | 36 | 9.99 / 22.56 / 85.31 | 26.57 | 9.81 | 0 / 5 / 8 | WidgetRenderer_Activities (26/36) |
| scroll | 40 | 25.70 / 114.61 / 168.33 | 43.85 | 19.61 | 5 / 0 / 15 | knowledgeconstructiond (18/40) |
| drag | 40 | 85.94 / 95.33 / 161.78 | 48.57 | 19.61 | 8 / 0 / 12 | knowledgeconstructiond (40/40) |
| log | 38 | 14.15 / 25.83 / 129.97 | 21.46 | 9.81 | 1 / 6 / 10 | WidgetRenderer_Activities (23/38) |
| idle | 40 | 19.47 / 93.15 / 149.94 | 21.02 | 9.81 | 5 / 0 / 15 | signpost_reporter (33/40) |

Each typing block accepted 200 keys and reached the expected text. Each log block accepted 200 appends. The native motion feeder posted 2,400 inputs per scroll or drag block. Each idle block committed 38 caret frames. The 194 recorded blocks and five warmup blocks used the same 1200×800 pt drawable viewport at 2×. The macOS display configuration reported 3456×2234 native pixels at 120 Hz and stayed constant. There were no thermal or process-accounting errors. The load table records the original qualification checks. The post-review timestamp audit additionally invalidated 32 of 38 log blocks, including one arm in each of the two load-qualified log pairs. Per-block records include the top five background processes.

## Validation

- `scripts/check.sh` passed with 1,878 passed, seven ignored and zero failed. The eight P3a work-budget workloads passed with one expected rejection each. The same eight P3a workloads also passed, with all eight expected rejections, in a separate optimized fat LTO test executable.
- Candidate source verification passed, including 771 Python tests. All nine native Metal proofs and the scroll-shift oracle passed.
- The frozen benchmark binaries both used one codegen unit and the same native input library. Neither used the counting allocator or work counters. The confirmed compiler flags were `-C lto=thin` for A and `-C lto=fat` for B. No dependencies were added.

## Recommendation

**Keep ThinLTO — fat LTO −11.84% size, +131.67 s clean build, +144.28 s Lab rebuild, runtime unverified (A/A controls failed under macOS background load).** The controls provided zero qualified runtime comparisons, so the two-workload CPU GAIN requirement and the latency requirement remain unverified. The release profile is unchanged.
