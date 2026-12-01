# P5 Rust 1.100.1 trial

The repository and native validation jobs use Rust 1.100.1 for this trial. Keep the current dependency versions and the workspace and Kit fixture lockfiles. The workspace package metadata still declares the existing minimum Rust version.

Rust 1.100.1 is the stable point release published on November 27, 2026. It fixes an iterator inference regression from 1.100.0. See the [Rust 1.100.1 announcement](https://blog.rust-lang.org/2026/11/27/Rust-1.100.1/).

## Compiler selection

`scripts/check.sh` now uses the compiler and rustdoc selected by the repository pin. The Kit 0.9 compile and proof drivers and source-verification Rust proofs resolve the same pin. The native CI installation and Playground story smoke use 1.100.1. Source/release verification routing and test assertions stay as configured.

The plain release benchmark emitted the same warning set with both compilers. The new strict production Clippy gate found a redundant clone of the disconnect button's accessibility description in `graph_view/rendering.rs`. The label takes ownership at its last use, so the trial passes the existing value directly.

## Comparison

Use both plain release executables with the same editing, presentation and damage settings. The older executable comes from the borrowed-text adoption merge on Rust 1.98.0. The new executable uses Rust 1.100.1. Run the identical-new-binary A/A first, then AB, BA and AB for a workload that qualifies. Report Immediate and Total separately for warm typing and use the existing headless scroll fixture. The [headless measurement rules](MEASUREMENT_RULES.md#headless-internal-efficiency-comparisons) define the timed scopes and verdicts.

## Results

Each arm measured 2,000 operations. The CPU columns show the median of batch CPU means. The p10 columns use nearest-rank wall time. Each control met the ±3% threshold.

| Workload | New/new A/A CPU / p10 change | Old → new CPU ms/op | Old → new p10 wall ms | Verdict |
|---|---:|---:|---:|---|
| Typing Immediate | +2.34% / +0.83% | 0.4391 → 0.4321 | 0.2991 → 0.2919 | INCONCLUSIVE |
| Typing Total | +1.57% / +0.82% | 1.7536 → 1.7327 | 1.0877 → 1.0707 | NEUTRAL |
| Headless scroll | −0.16% / −0.63% | 0.1468 → 0.1454 | 0.1324 → 0.1318 | NEUTRAL |


| Workload | AB CPU / p10 | BA CPU / p10 | AB CPU / p10 |
|---|---:|---:|---:|
| Typing Immediate | −2.98% / −3.08% | −0.54% / −1.58% | −1.96% / −2.41% |
| Typing Total | −1.71% / −2.04% | −0.02% / −0.70% | −1.19% / −1.61% |
| Headless scroll | +1.16% / +0.60% | −1.17% / −0.98% | −0.97% / −0.44% |


No workload met the regression rule. The first Immediate p10 pair crossed the neutral boundary while its CPU change fell short of the gain threshold. The combined Immediate result is inconclusive. These measurements cover headless CPU work.

## Validation

- Full repository check, strict production and benchmark Clippy, and all nine P3a work-budget cases passed.
- Both 300-step scene checks and all nine native Metal proofs passed. The packaged Playground passed its isolated launch smoke.
- Candidate source verification and both Fast patch-stack checks passed. Kit 0.9 compiled and passed its proofs with an empty and then a warm Cargo cache. Both resolutions matched the committed lockfile on all 979 package identities. The workspace and Kit fixture lockfiles are unchanged.

## Stage R notes

Rust 1.100 stabilizes the core `Allocator` trait and allocator-backed `Vec` and `Box` APIs. For R-RENDER, first validate reused owned buffers with the warm benchmark. If short-lived buffers still dominate allocation after that, evaluate a frame-scoped allocator for RustUI-owned temporary geometry and style arrays. Persistent scene buffers, references consumed by a later frame, and editing snapshots need lifetimes outside such an arena. Measure peak retained memory and verify destructors run before reusing its storage. Screen correctness and latency still use the native checks.

Rust 1.100 also stabilizes the never type. This trial keeps its use and the `DropGuard` API outside the migration. See the [Rust 1.100 API announcement](https://blog.rust-lang.org/2026/11/12/Rust-1.100.0/).
