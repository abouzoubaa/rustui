# P3b — Local timing budgets

Run `scripts/check.sh --perf` on the calibration Mac. This measures application work in a headless Lab process. Native smoothness and input-to-screen latency are covered by separate checks. The ordinary check and source CI retain the existing P3a work-count budgets. Timing on shared CI runners is too variable for calibrated ceilings.

## Method

The gate builds a plain release Lab benchmark on the pinned compiler. Each workload runs as an adjacent identical-binary pair. When median process CPU/op or nearest-rank p10 wall/op differs by more than 3%, the gate lists the unstable timing rows and retries them once. Both attempts are printed. Qualified rows retain their first result. A second unstable control reports **INCONCLUSIVE** and exits 2. A qualified ceiling failure ends the run immediately. Invalid or missing samples also exit 2 and print their cause. A neutral control allows the median of the two arms to be checked against each ceiling. A qualified value above a ceiling reports **REGRESSION** and exits 1. Only an explicit **PASS** supplies timing evidence. A machine mismatch prints **uncalibrated** and exits 0 to skip this local check.

The shipping G5 profile and borrowed editor text apply. Display sync stays on, damage stays off and P4-4 cheap-first takes its adopted default, on. Realistic typing runs ten batches of 200 keys. Immediate ends at the first scene with the edit. Total also drains the work caused by the key. The rare edits each use 100 independently opened, warmed editor states, scored in groups of ten. Scroll and log append use 2,000 operations in 100-operation batches. All setup and correctness checks remain outside each operation's timers.

The reference requires the same host, OS build, compiler and active power mode. The file contains a SHA-256 fingerprint of the host UUID with a project-specific prefix. The UUID itself is absent. Measurements are in milliseconds per operation. The baseline uses the median arm result among neutral calibration pairs for each timer. The allowance is twice the measured neutral range, rounded up to a microsecond.

## Reference ceilings

MacBookPro18,2 with Apple M1 Max, macOS 27.3 (26C5047e), Rust 1.100.1 (20ddd0171), on AC with power mode 0. Two A/A calibration sets ran on the candidate source from the Enter adoption merge `374abefb2`. Only realistic typing Immediate in set 1 missed qualification (CPU −3.33%). Its baseline uses set 2. All other timers use both sets. Each Enter position and closing delimiter was measured directly from its own independently warmed fixture. The former cheap-first-off calibration remains commented in `perf/timing-budgets.toml`.

| Timing row | Neutral pairs | CPU baseline | CPU margin | CPU ceiling | p10 wall baseline | p10 wall margin | p10 wall ceiling |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `block-close.immediate` | 2 | 0.8152 | 0.0390 | 0.8542 | 0.7546 | 0.0090 | 0.7636 |
| `block-close.total` | 2 | 14.9559 | 0.4830 | 15.4389 | 14.4723 | 0.0950 | 14.5672 |
| `log` | 2 | 0.5756 | 0.0100 | 0.5856 | 0.5353 | 0.0240 | 0.5593 |
| `newline-end.immediate` | 2 | 0.7571 | 0.0370 | 0.7941 | 0.7106 | 0.0080 | 0.7186 |
| `newline-end.total` | 2 | 3.2139 | 0.1490 | 3.3629 | 3.0621 | 0.0380 | 3.1001 |
| `newline-middle.immediate` | 2 | 0.8021 | 0.0160 | 0.8181 | 0.7414 | 0.0200 | 0.7614 |
| `newline-middle.total` | 2 | 3.9558 | 0.1060 | 4.0617 | 3.7442 | 0.0320 | 3.7762 |
| `newline-start.immediate` | 2 | 0.7318 | 0.0730 | 0.8048 | 0.6788 | 0.0110 | 0.6898 |
| `newline-start.total` | 2 | 3.0307 | 0.2260 | 3.2567 | 2.8669 | 0.0570 | 2.9239 |
| `scroll` | 2 | 0.1451 | 0.0060 | 0.1511 | 0.1328 | 0.0020 | 0.1348 |
| `string-close.immediate` | 2 | 0.8351 | 0.0340 | 0.8691 | 0.7639 | 0.0120 | 0.7759 |
| `string-close.total` | 2 | 11.9422 | 0.5490 | 12.4912 | 11.5465 | 0.2700 | 11.8165 |
| `typing.immediate` | 1 | 0.3549 | 0.0010 | 0.3559 | 0.2980 | 0.0030 | 0.3010 |
| `typing.total` | 2 | 1.6657 | 0.0630 | 1.7287 | 1.0829 | 0.0180 | 1.1009 |

The negative test adds a stable artificial cost to each of the 28 metrics in turn, in both identical arms. A/A remains neutral and the targeted ceiling fails in every case. A separate test makes the control unstable and expects INCONCLUSIVE before checking any ceiling.

## Replay verification

The independent candidate-build replay returned **PASS** on its first identical-binary control. All 28 CPU and wall measurements qualified and met their limits. Immediate CPU at Enter start, middle and end measured 0.7302, 0.7952 and 0.7573 ms respectively. Block-comment and string close Total CPU measured 15.0575 and 12.0017 ms. The suite exercised the retry and terminal regression paths separately using controlled inputs.

The earlier cheap-first-off replay returned **INCONCLUSIVE** on string-close Immediate CPU (+3.45%). It supplies no passing release evidence.

## Native Enter check before calibration

A single diagnostic native A/B used the same instrumented release executable for two 60-second runs, at 10 posted Return keys/s through AppKit. It used the 10,000-line editor, 2× scale, 1200×800 pt, the shipping G5 profile, display sync on, damage off and the standard scrollbar animation for both arms. Metal `presentedTime` is the display clock. The oracle checked exact final editor and owner text, caret position, and whether the latest revision was painted.

| Metric | Cheap-first off | Cheap-first on |
| --- | ---: | ---: |
| Accepted edits, final text and caret correct | 600, yes | 600, yes |
| Fully joined input-to-presentation samples | 580 | 575 |
| Delivered versions superseded | 20 | 25 |
| Lost edits / order violations | 0 / 0 | 0 / 0 |
| Handler → presentedTime median / p95 | 29.30 / 35.25 ms | 26.58 / 29.34 ms |
| Native event timestamp → presentedTime median / p95 | 32.17 / 37.26 ms | 28.00 / 32.24 ms |
| Scenes built | 1,216 | 1,215 |
| Scrollbar-only alpha transitions detected at fixed editor state and thumb bounds | 0 | 0 |
| Process CPU seconds per second | 0.1719 | 0.1325 |
| Background during capture, percent of one core | 40.68% | 19.12% |

The off arm exceeded the 30% background ceiling and the 21.56-point difference exceeded the 5-point balance rule. `duetexpertd` used 22.13% of one core in the off arm. Both captures establish correctness and show no large extra scene-build count under real display pacing. The latency and process CPU differences remain descriptive. The owner adopted cheap-first on separate headless CPU and correctness evidence. This pair does not contribute to the decision. The original scene attribution is in the [P4-4 report](P4-4-enter.md#why-repeated-enter-built-more-scenes).
