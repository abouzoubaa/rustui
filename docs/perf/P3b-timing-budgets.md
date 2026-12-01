# P3b — Local timing budgets

Run `scripts/check.sh --perf` on the calibration Mac. This measures application work in a headless Lab process. Native smoothness and input-to-screen latency are covered by separate checks. The ordinary check and source CI retain the existing P3a work-count budgets. Timing on shared CI runners is too variable for calibrated ceilings.

## Method

The gate builds a plain release Lab benchmark on the pinned compiler. Each workload runs as an adjacent identical-binary pair. If any median process CPU/op or nearest-rank p10 wall/op differs by more than 3% on A/A, the run reports **INCONCLUSIVE**, names the metric and exits 2. Invalid or missing samples also exit 2 and print their cause. A neutral control allows the median of the two arms to be checked against each ceiling. A qualified value above a ceiling reports **REGRESSION** and exits 1. A pass or an uncalibrated machine exits 0.

The shipping G5 profile and borrowed editor text apply. Display sync stays on, damage stays off and P4-4 cheap-first stays off. Realistic typing runs ten batches of 200 keys. Immediate ends at the first scene with the edit. Total also drains the work caused by the key. The rare edits each use 100 independently opened, warmed editor states, scored in groups of ten. Scroll and log append use 2,000 operations in 100-operation batches. All setup and correctness checks remain outside each operation's timers.

The reference requires the same host, OS build, compiler and active power mode. The file contains a SHA-256 fingerprint of the host UUID with a project-specific prefix. The UUID itself is absent. Measurements are in milliseconds per operation. The baseline uses the median arm result among neutral calibration pairs for each timer. The allowance is twice the measured neutral range, rounded up to a microsecond.

## Reference ceilings

MacBookPro18,2 with Apple M1 Max, macOS 27.3 (26C5047e), Rust 1.100.1 (20ddd0171), on AC with power mode 0. Two A/A sets were collected. Both timers for closing the block comment and string missed the CPU control in the first set, so those rows use only the second neutral set. All other rows use both sets.

| Timing row | Neutral pairs | CPU baseline | CPU margin | CPU ceiling | p10 wall baseline | p10 wall margin | p10 wall ceiling |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `block-close.immediate` | 1 | 0.8148 | 0.0330 | 0.8478 | 0.7486 | 0.0150 | 0.7636 |
| `block-close.total` | 1 | 14.8317 | 0.1420 | 14.9737 | 14.3063 | 0.1860 | 14.4923 |
| `log` | 2 | 0.5763 | 0.0110 | 0.5873 | 0.5341 | 0.0090 | 0.5431 |
| `newline-end.immediate` | 2 | 6.2109 | 0.0480 | 6.2589 | 6.0667 | 0.0180 | 6.0847 |
| `newline-end.total` | 2 | 8.6923 | 0.0790 | 8.7713 | 8.4535 | 0.0800 | 8.5335 |
| `newline-middle.immediate` | 2 | 6.2409 | 0.1130 | 6.3540 | 6.1155 | 0.0550 | 6.1705 |
| `newline-middle.total` | 2 | 9.4662 | 0.1410 | 9.6072 | 9.1671 | 0.1310 | 9.2981 |
| `newline-start.immediate` | 2 | 6.1623 | 0.0510 | 6.2133 | 6.0402 | 0.0170 | 6.0572 |
| `newline-start.total` | 2 | 8.5085 | 0.2000 | 8.7085 | 8.2753 | 0.0790 | 8.3543 |
| `scroll` | 2 | 0.1458 | 0.0020 | 0.1478 | 0.1311 | 0.0020 | 0.1331 |
| `string-close.immediate` | 1 | 0.8261 | 0.0050 | 0.8311 | 0.7593 | 0.0030 | 0.7623 |
| `string-close.total` | 1 | 11.8626 | 0.0410 | 11.9036 | 11.3764 | 0.0040 | 11.3804 |
| `typing.immediate` | 2 | 0.4353 | 0.0160 | 0.4513 | 0.2980 | 0.0170 | 0.3150 |
| `typing.total` | 2 | 1.7373 | 0.0760 | 1.8133 | 1.0865 | 0.0420 | 1.1285 |

The negative test adds a stable artificial cost to each of the 28 metrics in turn, in both identical arms. A/A remains neutral and the targeted ceiling fails in every case. A separate test makes the control unstable and expects INCONCLUSIVE before checking any ceiling.

## Replay verification

The first independent `scripts/check.sh --perf` replay on the reference Mac returned **INCONCLUSIVE** (exit 2). The two identical-binary arms differed by +3.45% for string-close Immediate CPU. Every other timer and metric was within ±3%. No ceiling verdict was issued and the recorded margins were left as calibrated. This verifies the real invalid-control path. The deterministic tests verify the qualified PASS path, each of the 28 ceiling failures and the uncalibrated early exit.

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

The off arm exceeded the 30% background ceiling and the 21.56-point difference exceeded the 5-point balance rule. `duetexpertd` used 22.13% of one core in the off arm. Both captures establish correctness and show no large extra scene-build count under real display pacing. The latency and process CPU differences remain descriptive. This single unqualified pair leaves the recommendation at **KEEP OPT-IN**. The original scene attribution is in the [P4-4 report](P4-4-enter.md#why-repeated-enter-built-more-scenes).
