# P3b — Local timing budgets

Run `scripts/check.sh --perf` on the calibration Mac. This measures application work in a headless Lab process. Native smoothness and input-to-screen latency are covered by separate checks. The ordinary check and source CI retain the existing P3a work-count budgets. Timing on shared CI runners is too variable for calibrated ceilings.

## Method

The gate builds a plain release Lab benchmark on the pinned compiler. Each workload runs as an adjacent identical-binary pair. When median process CPU/op or nearest-rank p10 wall/op differs by more than 3%, the gate lists the unstable timing rows and retries them once. Both attempts are printed. Qualified rows retain their first result. A second unstable control reports **INCONCLUSIVE** and exits 2. A qualified ceiling failure ends the run immediately. Invalid or missing samples also exit 2 and print their cause. A neutral control allows the median of the two arms to be checked against each ceiling. A qualified value above a ceiling reports **REGRESSION** and exits 1. Only an explicit **PASS** supplies timing evidence. A machine mismatch prints **uncalibrated** and exits 0 to skip this local check.

The shipping G5 profile and borrowed editor text apply. Display sync stays on, damage stays off and P4-4 cheap-first takes its adopted default, on. Realistic typing runs ten batches of 200 keys. Immediate ends at the first scene with the edit. Total also drains the work caused by the key. The rare edits each use 100 independently opened, warmed editor states, scored in groups of ten. Scroll and log append use 2,000 operations in 100-operation batches. All setup and correctness checks remain outside each operation's timers.

The reference requires the same host, OS build, compiler and active power mode. The file contains a SHA-256 fingerprint of the host UUID with a project-specific prefix. The UUID itself is absent. Measurements are in milliseconds per operation. Each complete calibration launch must qualify for both metrics on all 14 workload rows. An unstable launch gets at most one complete replacement. The median of five qualified A/A midpoints is the new baseline for each metric. Its allowance is the larger of the existing A/A margin and 1.5 × the between-run range. Only five qualified launches can replace the ceilings. The sixth run uses the ordinary gate rules above.

## Independent release calibration

Both historical runs logged the same SHA-256. The frozen plain Lab executable used here has those same bytes.

| Artifact | SHA-256 |
| --- | --- |
| Original approved-only calibration | `c7f10397995fed63e629fc4773ffb642d744acf46a9a8390556f27741d6cc175` |
| Original gate | `c7f10397995fed63e629fc4773ffb642d744acf46a9a8390556f27741d6cc175` |
| Independent release calibration | `c7f10397995fed63e629fc4773ffb642d744acf46a9a8390556f27741d6cc175` |

Build inputs were the approved-only 0.6.0 sources, locked offline dependencies and Rust 1.100.1. The Lab headless bench used only its headless-bench feature, opt-level 3, ThinLTO, one codegen unit and no debug info or counting allocator. The benchmark launcher removed custom Rust flags and profile overrides. Both text defaults were on, G5 was on, damage was off and display sync was on. The reference was the same M1 Max MacBookPro18,2, macOS 27.3 (26C5047e), on AC in power mode 0.

The benchmark source and dependency inputs are recorded on release revision `30a5afe7de0acabcf10b6eec9a44c0f91da217e2`. Cargo.lock SHA-256 is `64725a40aca6678ee317b48722135e8406eed0ad88b73e78885ec6a87108f0b5`; the [release patch manifest](../RELEASE-0.6.0-patches.md) identifies the approved inputs.

Each numbered run launched separately. A run qualified only when both metrics in every row were within the inclusive ±3% A/A limit. Each unqualified launch had one full replacement. A qualified launch contributed one midpoint per metric.

| Run | Attempt | Control | Largest absolute arm change (signed) | Outside ±3% |
| ---: | ---: | --- | --- | --- |
| 1 | 1 | Qualified | newline-start.immediate cpu_ms -1.865% | — |
| 2 | 1 | Qualified | typing.total wall_p10_ms -1.790% | — |
| 3 | 1 | Unqualified | newline-middle.immediate cpu_ms +3.365% | newline-middle.immediate cpu_ms +3.365% |
| 3 | 2 | Qualified | newline-end.immediate cpu_ms -1.655% | — |
| 4 | 1 | Qualified | block-close.immediate cpu_ms -1.961% | — |
| 5 | 1 | Qualified | newline-start.immediate cpu_ms +2.969% | — |

All times below are ms/op. Spread is the maximum minus the minimum of the five qualified midpoints. The old margin is the A/A-derived allowance in force before these launches.

| Fixture | Metric | Median | Min | Max | Spread | Old margin | Old margin < spread | New margin | New ceiling |
| --- | --- | ---: | ---: | ---: | ---: | ---: | --- | ---: | ---: |
| block-close.immediate | cpu_ms | 0.817950 | 0.811400 | 0.818950 | 0.007550 | 0.043000 | No | 0.043000 | 0.860950 |
| block-close.immediate | wall_p10_ms | 0.751583 | 0.749125 | 0.751854 | 0.002729 | 0.013000 | No | 0.013000 | 0.764583 |
| block-close.total | cpu_ms | 14.916650 | 14.800450 | 14.978750 | 0.178300 | 0.117000 | Yes | 0.267450 | 15.184100 |
| block-close.total | wall_p10_ms | 14.340625 | 14.235895 | 14.445792 | 0.209896 | 0.359000 | No | 0.359000 | 14.699625 |
| log | cpu_ms | 0.570780 | 0.568028 | 0.579492 | 0.011465 | 0.006000 | Yes | 0.017197 | 0.587978 |
| log | wall_p10_ms | 0.528042 | 0.526167 | 0.534021 | 0.007854 | 0.004000 | Yes | 0.011781 | 0.539822 |
| newline-end.immediate | cpu_ms | 0.760025 | 0.756425 | 0.773150 | 0.016725 | 0.031000 | No | 0.031000 | 0.791025 |
| newline-end.immediate | wall_p10_ms | 0.700209 | 0.699500 | 0.708708 | 0.009208 | 0.020000 | No | 0.020000 | 0.720209 |
| newline-end.total | cpu_ms | 3.258075 | 3.201100 | 3.268550 | 0.067450 | 0.132000 | No | 0.132000 | 3.390075 |
| newline-end.total | wall_p10_ms | 3.023750 | 3.011896 | 3.068396 | 0.056500 | 0.158000 | No | 0.158000 | 3.181750 |
| newline-middle.immediate | cpu_ms | 0.796500 | 0.788500 | 0.802950 | 0.014450 | 0.054000 | No | 0.054000 | 0.850500 |
| newline-middle.immediate | wall_p10_ms | 0.738854 | 0.735250 | 0.747855 | 0.012605 | 0.033000 | No | 0.033000 | 0.771854 |
| newline-middle.total | cpu_ms | 3.960375 | 3.930825 | 3.998775 | 0.067950 | 0.216000 | No | 0.216000 | 4.176375 |
| newline-middle.total | wall_p10_ms | 3.695041 | 3.677062 | 3.746604 | 0.069542 | 0.185000 | No | 0.185000 | 3.880041 |
| newline-start.immediate | cpu_ms | 0.729775 | 0.719675 | 0.734300 | 0.014625 | 0.056000 | No | 0.056000 | 0.785775 |
| newline-start.immediate | wall_p10_ms | 0.672854 | 0.667917 | 0.679021 | 0.011104 | 0.031000 | No | 0.031000 | 0.703854 |
| newline-start.total | cpu_ms | 3.019250 | 2.995200 | 3.054800 | 0.059600 | 0.145000 | No | 0.145000 | 3.164250 |
| newline-start.total | wall_p10_ms | 2.842396 | 2.825958 | 2.881000 | 0.055042 | 0.135000 | No | 0.135000 | 2.977396 |
| scroll | cpu_ms | 0.144993 | 0.144668 | 0.145603 | 0.000935 | 0.004000 | No | 0.004000 | 0.148993 |
| scroll | wall_p10_ms | 0.130312 | 0.129813 | 0.131354 | 0.001541 | 0.004000 | No | 0.004000 | 0.134313 |
| string-close.immediate | cpu_ms | 0.831575 | 0.821825 | 0.835675 | 0.013850 | 0.015000 | No | 0.020775 | 0.852350 |
| string-close.immediate | wall_p10_ms | 0.763271 | 0.761667 | 0.771375 | 0.009708 | 0.003000 | Yes | 0.014563 | 0.777834 |
| string-close.total | cpu_ms | 11.931475 | 11.872050 | 12.066100 | 0.194050 | 0.723000 | No | 0.723000 | 12.654475 |
| string-close.total | wall_p10_ms | 11.451334 | 11.355438 | 11.527708 | 0.172270 | 0.478000 | No | 0.478000 | 11.929334 |
| typing.immediate | cpu_ms | 0.350073 | 0.345893 | 0.355693 | 0.009800 | 0.023000 | No | 0.023000 | 0.373073 |
| typing.immediate | wall_p10_ms | 0.292938 | 0.292375 | 0.296375 | 0.004000 | 0.010000 | No | 0.010000 | 0.302938 |
| typing.total | cpu_ms | 1.645843 | 1.642797 | 1.674101 | 0.031304 | 0.094000 | No | 0.094000 | 1.739843 |
| typing.total | wall_p10_ms | 1.069771 | 1.066646 | 1.091229 | 0.024583 | 0.044000 | No | 0.044000 | 1.113771 |

4 of 28 old margins were smaller than their between-run spread. block-close.total cpu_ms, log cpu_ms, log wall_p10_ms, string-close.immediate wall_p10_ms.

The budget file preserves all prior ceilings in comments. The independent gate uses the same executable and a fresh set of samples.

The negative test adds a stable artificial cost to each of the 28 metrics in turn, in both identical arms. A/A remains neutral and the targeted ceiling fails in every case. A separate test makes the control unstable and expects INCONCLUSIVE before checking any ceiling.

## Independent sixth gate

The independent sixth gate passed all 28 release ceilings on its first control and exited 0. Its SHA-256 was `c7f10397995fed63e629fc4773ffb642d744acf46a9a8390556f27741d6cc175`. String close Immediate CPU measured 0.8323 ms against the new 0.852350 ms ceiling. Its five-run baseline was 0.831575 ms, up from the previous calibration’s 0.809000 ms. Gate readings below are in ms/op. The previous 0.8364 ms reading was excluded from calibration.

```text
Identical-binary A/A attempt 1/2
A/A typing-warm, 2000 samples per arm
A/A typing-newline, 100 samples per arm
A/A typing-edit-matrix, 100 samples per arm
A/A scroll, 2000 samples per arm
A/A log, 2000 samples per arm
typing.immediate  CPU 0.3521 ms  p10 wall 0.2957 ms  A/A +1.17% / +0.72%
typing.total  CPU 1.6515 ms  p10 wall 1.0751 ms  A/A +0.48% / +0.17%
newline-start.immediate  CPU 0.7339 ms  p10 wall 0.6717 ms  A/A -0.75% / +0.53%
newline-start.total  CPU 3.0506 ms  p10 wall 2.8557 ms  A/A -0.55% / -0.33%
newline-middle.immediate  CPU 0.7918 ms  p10 wall 0.7396 ms  A/A -0.84% / -0.11%
newline-middle.total  CPU 3.9626 ms  p10 wall 3.7082 ms  A/A +0.79% / +0.66%
newline-end.immediate  CPU 0.7576 ms  p10 wall 0.7051 ms  A/A +0.54% / +0.46%
newline-end.total  CPU 3.2116 ms  p10 wall 3.0424 ms  A/A -0.27% / +0.26%
block-close.immediate  CPU 0.8094 ms  p10 wall 0.7556 ms  A/A -0.59% / -2.28%
block-close.total  CPU 14.8930 ms  p10 wall 14.4437 ms  A/A -0.78% / -0.71%
string-close.immediate  CPU 0.8323 ms  p10 wall 0.7676 ms  A/A +2.20% / -1.11%
string-close.total  CPU 11.9722 ms  p10 wall 11.4567 ms  A/A +0.41% / -0.40%
scroll  CPU 0.1442 ms  p10 wall 0.1295 ms  A/A -0.89% / -0.77%
log  CPU 0.5641 ms  p10 wall 0.5238 ms  A/A +0.40% / -0.13%
PASS
```
