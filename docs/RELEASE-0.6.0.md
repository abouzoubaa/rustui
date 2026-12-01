# RustUI 0.6.0 release preparation

**Status: draft.** The approved release catalog separates product code from the integration recorders. **Release blocked by P3b.** Closing a Rust string exceeded its Immediate CPU ceiling in a qualified run. The owner controls release authorization.

## Configuration

| Control | Intended macOS default | Verification and evidence |
| --- | --- | --- |
| `RUSTUI_G5_PROFILE` | On. Set to `0` to opt out. | [Profile selection](../crates/rustui-gpui-fast/src/fast/g5_profile.rs) and [G5 switch inventory](perf/G5-SUMMARY.md). |
| `GPUI_FAST_NO_DISPLAY_SYNC` | Off. Display synchronization is on. | [Windowed Metal selection](../crates/rustui-gpui-fast-macos/src/fast/display_sync.rs). |
| `RUSTUI_DAMAGE` | Off. Only `1` or `verify` enables damage. | [Frame configuration](../crates/rustui-gpui-fast-apple/src/fast/damage/frame.rs) and [Stage G closeout](perf/G-close.md). |
| `RUSTUI_DAMAGE_SCROLL_SHIFT` and `RUSTUI_DAMAGE_SCROLL_DECLARED` | Off. Both require explicit selection and active damage tracking. | [Scroll configuration](../crates/rustui-gpui-fast/src/fast/damage/scroll.rs). |
| `GPUI_FAST_REFRESH_SLOT_COALESCE` | Off. The profile's established coalescing remains active. | [Runtime selector](../crates/rustui-gpui-fast/src/fast/change_present.rs) and [P2-3 comparison](perf/P2-3-refresh-slot-coalesce.md). |
| `RUSTUI_P4_EDITOR_BORROW_TEXT` | On. Set to `0` to restore text materialization. | [Editor implementation](../crates/rustui/src/components/advanced/code_editor.rs) and [P4-3b memory results](perf/P4-3b-experiments.md). |
| `RUSTUI_P4_ENTER_CHEAP_FIRST` | On. Set to `0` to restore eager syntax lookups. | [Kit Enter implementation](../crates/rustui-gpui-base/src/input/base/state.rs) and [P4-4 smart-indent oracle](perf/P4-4-enter.md). |

The G5 profile selects immediate presentation, ordinary coalescing, external change demand, draw-first editing, native scheduling, input-scoped demand, late drawable acquisition, editor bookkeeping and visible-line reuse, and the pinned Rust injection fast paths. The macOS 13 frame-source fallback remains part of the intended configuration. The complete [G5 inventory](perf/G5-SUMMARY.md) distinguishes product switches, experiments and benchmark controls. GPUI Fast remains at 0.1.14 and GPUI Kit at 0.9.1. The reference compiler is Rust 1.100.1.

| Other controls in the release | Effective with the environment unset | Evidence |
| --- | --- | --- |
| `GPUI_FAST_IMMEDIATE_PRESENT`, `GPUI_FAST_IMMEDIATE_COALESCE`, `GPUI_FAST_IMMEDIATE_ANY_CHANGE`, `GPUI_FAST_NATIVE_SCHEDULER`, `GPUI_FAST_INPUT_SCOPED_DEMAND`, `GPUI_FAST_LATE_DRAWABLE` | On through the macOS G5 profile. The immediate input hold is 250 ms unless `GPUI_FAST_IMMEDIATE_HOLD_MS` overrides it. | [G5 presentation results and legacy fallback](perf/G5-SUMMARY.md) |
| `RUSTUI_DRAW_FIRST`, `RUSTUI_G5_TRIM_EDITOR`, `RUSTUI_G5_PREPAINT_REUSE`, `RUSTUI_G5_L9_SCOPED`, `RUSTUI_HL_FASTPATH` | On through the macOS G5 profile. Grammar and revision checks still govern individual edits. | [Editor and injection evidence](perf/G5-SUMMARY.md) |
| `GPUI_FAST_VIEW_DISPLAY_LINK`, `GPUI_FAST_FORCE_LEGACY_LINK`, `GPUI_FAST_IMMEDIATE_TRANSACTION` | Off. The standard frame source is chosen at runtime. | [Frame-source results](perf/G5-2-frame-sources.md) |
| `RUSTUI_DAMAGE_DECLARED`, `RUSTUI_DAMAGE_BACKOFF`, `RUSTUI_DAMAGE_VERIFY` | Off. These controls require an explicit damage configuration. | [Damage closeout](perf/G-close.md) |
| `GPUI_FAST_TRACE_WAKES`, `RUSTUI_G5_PREPAINT_VERIFY`, `RUSTUI_G5_L9_LOG` | Off. Historical input, latency, scheduling and GPU measurement recorders are documented separately in the patch manifest. | [Disposition of each recorder](RELEASE-0.6.0-patches.md) |

## Evidence required for release

| Check | Evidence available |
| --- | --- |
| Candidate baseline | The P3b integration build passed all 28 timing limits after the Enter default changed. Each rare edit has a direct fixture. The previous calibration is preserved. [P3b](perf/P3b-timing-budgets.md) · [reference budgets](../perf/timing-budgets.toml) |
| Approved Kit sources | Twenty-one ordered release extensions on the existing Kit 0.9.1 catalog were replayed and reversed, including new-file absence. The release omits the test-only caret trial and full-syntax counting hooks. [Patch manifest](RELEASE-0.6.0-patches.md) |
| Approved Fast sources | The manifest lists each promoted patch and every differing source image. The Fast catalog has 65 inherited entries, 21 shared Kit extensions and 35 Fast extensions. The historical diagnostics remain available on the integration branch. [Source comparison](RELEASE-0.6.0-patches.md#source-tree-equivalence) |
| Work and correctness on approved sources | The full check passed 1,879 tests, with 7 ignored and 0 failed. All nine work-count rows matched the tested candidate exactly, including allocations and bytes. Both 300-step drag and scroll scene tests passed. Nine Metal proofs and 15 scroll cases of 300 frames each passed. The isolated Playground stayed open for 10 seconds with no new crash report. [Work budgets](../perf/budgets.toml) |
| Timing on approved sources | All 28 limits were recalibrated from the approved release on the M1 Max using Rust 1.100.1. The two A/A calibration sets qualified 13 and 14 workload rows. The independent gate qualified all 14 rows on its first A/A attempt. String close Immediate CPU reached **0.8364 ms** against **0.8240 ms** (A/A CPU −1.18%, p10 wall +0.44%). The other 27 metrics met their ceilings. The gate returned **REGRESSION** and was not retried. [Release PR](https://github.com/abouzoubaa/rustui/pull/215). [Per-fixture budgets](perf/P3b-timing-budgets.md) |
| Consumer and source CI | A fresh external Cargo project resolved RustUI, Kit and the native Fast crates from the release branch without workspace patch overrides. It checked the exported profile and refresh-slot selectors and compiled the four private selectors from the resolved sources. All six defaults matched the table. Local approved-only source verification passed, including 788 verification tests. Remote source CI is tracked on the [release PR](https://github.com/abouzoubaa/rustui/pull/215). |

The headless Enter and text-borrowing measurements describe editor processing and allocation traffic. The unqualified native Enter pair, including the eleven unclassified scene differences, supplies no release latency or visual evidence. [Enter adoption evidence](perf/P4-4-enter.md)

## Owner checks

Windowed display sync off still needs a tearing, power and physical-keyboard session. Damage tracking still needs an owner power comparison. Refresh-slot coalescing still needs real trackpad evidence. These experiments stay opt-in. [Owner session](perf/G5-owner-session.md) · [Refresh-slot comparison](perf/P2-3-refresh-slot-coalesce.md)

The [performance playbook](perf/PLAYBOOK.md) describes how to repeat the measurements and recalibrate the budgets on a new platform. Publishing and tagging require the owner's release decision.
