# P3b — Local timing budgets

Run `scripts/check.sh --perf` on the calibration Mac. This measures application work in a headless Lab process. Native smoothness and input-to-screen latency are covered by separate checks. The ordinary check and source CI retain the existing P3a work-count budgets. Timing on shared CI runners is too variable for calibrated ceilings.

## Method

The gate builds a plain release Lab benchmark on the pinned compiler. Each workload runs as an adjacent identical-binary pair. When median process CPU/op or nearest-rank p10 wall/op differs by more than 3%, the gate lists the unstable timing rows and retries them once. Both attempts are printed. Qualified rows retain their first result. A second unstable control reports **INCONCLUSIVE** and exits 2. A qualified ceiling failure ends the run immediately. Invalid or missing samples also exit 2 and print their cause. A neutral control allows the median of the two arms to be checked against each ceiling. A qualified value above a ceiling reports **REGRESSION** and exits 1. Only an explicit **PASS** supplies timing evidence. A machine mismatch prints **uncalibrated** and exits 0 to skip this local check.

The shipping G5 profile and borrowed editor text apply. Display sync stays on, damage stays off and P4-4 cheap-first takes its adopted default, on. Realistic typing runs ten batches of 200 keys. Immediate ends at the first scene with the edit. Total also drains the work caused by the key. The rare edits each use 100 independently opened, warmed editor states, scored in groups of ten. Scroll and log append use 2,000 operations in 100-operation batches. All setup and correctness checks remain outside each operation's timers.

The reference requires the same host, OS build, compiler and active power mode. The file contains a SHA-256 fingerprint of the host UUID with a project-specific prefix. The UUID itself is absent. Measurements are in milliseconds per operation. The baseline uses the median arm result among neutral calibration pairs for each timer. The allowance is twice the measured neutral range, rounded up to a microsecond.

## Reference ceilings

Calibrated on the approved-only 0.6.0 sources on the reference M1 Max with Rust 1.100.1, cheap-first Enter and borrowed text enabled. Each rare edit was measured in its own warm fixture. Set 1 was neutral for 13 of 14 rows. String close Immediate CPU differed by +3.30% in set 1 and −0.92% in set 2, so only set 2 supplies that baseline. All other rows qualified twice. The integration and cheap-first-off calibrations are preserved as comments in the budget file.

| Timing row | Neutral pairs | CPU baseline | CPU margin | CPU ceiling | p10 wall baseline | p10 wall margin | p10 wall ceiling |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| `block-close.immediate` | 2 | 0.8039 | 0.0430 | 0.8469 | 0.7457 | 0.0130 | 0.7587 |
| `block-close.total` | 2 | 14.8558 | 0.1170 | 14.9728 | 14.3307 | 0.3590 | 14.6897 |
| `log` | 2 | 0.5648 | 0.0060 | 0.5708 | 0.5242 | 0.0040 | 0.5282 |
| `newline-end.immediate` | 2 | 0.7541 | 0.0310 | 0.7851 | 0.7025 | 0.0200 | 0.7225 |
| `newline-end.total` | 2 | 3.2340 | 0.1320 | 3.3660 | 3.0332 | 0.1580 | 3.1912 |
| `newline-middle.immediate` | 2 | 0.7935 | 0.0540 | 0.8475 | 0.7406 | 0.0330 | 0.7736 |
| `newline-middle.total` | 2 | 3.9488 | 0.2160 | 4.1648 | 3.7244 | 0.1850 | 3.9094 |
| `newline-start.immediate` | 2 | 0.7194 | 0.0560 | 0.7753 | 0.6750 | 0.0310 | 0.7060 |
| `newline-start.total` | 2 | 3.0404 | 0.1450 | 3.1854 | 2.8584 | 0.1350 | 2.9934 |
| `scroll` | 2 | 0.1458 | 0.0040 | 0.1498 | 0.1304 | 0.0040 | 0.1344 |
| `string-close.immediate` | 1 | 0.8090 | 0.0150 | 0.8240 | 0.7580 | 0.0030 | 0.7610 |
| `string-close.total` | 2 | 11.9705 | 0.7230 | 12.6935 | 11.4540 | 0.4780 | 11.9320 |
| `typing.immediate` | 2 | 0.3482 | 0.0230 | 0.3712 | 0.2940 | 0.0100 | 0.3040 |
| `typing.total` | 2 | 1.6428 | 0.0940 | 1.7368 | 1.0741 | 0.0440 | 1.1181 |

The negative test adds a stable artificial cost to each of the 28 metrics in turn, in both identical arms. A/A remains neutral and the targeted ceiling fails in every case. A separate test makes the control unstable and expects INCONCLUSIVE before checking any ceiling.
