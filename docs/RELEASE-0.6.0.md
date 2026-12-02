# RustUI 0.6.0 release preparation

**Release verification on PR #217.** The first clean candidate exposed four failures. The repair and the original measurements are recorded separately below.

## V060-R consolidated repair

Source CI on `63e2ed994` **failed** with Clippy `bool_comparison` at `tracked_dialog.rs:29`. The repair preserves the assertion and uses negation.

The crates.io index checksum for cosmic-text 0.19.0 is `be17b688510d934ce13f48a2beba700e11583e281e0fda99c22bb256a14eda73`. The downloaded official archive matched it. Applying the exact approved patch in a temporary directory produced a byte match for all 113 files including both changes to `src/shape.rs`. The current catalog maps all 113 pristine files to their official digests. The approved manifest records the old and new catalog hashes and their origin.

The [full vendor inventory](../scripts/data/v060-vendor-catalogs.tsv) and [check inventory](../scripts/historical/README.md) document the wider comparison. Of 968 checksum-authenticated archives, 632 matched after patch replay and 336 had differences. For 311 the file differences are confined to Git ignore/attributes metadata. Other findings include 19 missing package lockfiles, two missing original manifests, two added Cargo cache markers, and two Kit manifests with an extra optional dependency flag recorded by the separate approved Kit source check. Two inactive `cc` versions (1.11.1 and 1.11.2) are each missing four Rust source files under `src/target`; repository ignore rules match those paths. Both native product graphs resolve `cc` 1.8.0. The audit retains the failures for disposition.

### Vendor restoration and native focus repair

The pinned Cargo vendoring command independently omitted 334 Git metadata paths. The inventory records each package and relative path. The verifier permits these two metadata filenames only when the path exists in the authenticated archive, has no patch and is absent from both the vendored files and catalog. It checks every other file against its archive and approved changes. Nineteen package lockfiles, eight C compiler target descriptions and two original manifests were restored from their authenticated archives. Two checkout-only Cargo cache markers and their catalog entries were removed. The Kit manifest normalization already recorded in the approved catalog now has a reversible upstream-to-vendor proof. All 968 packages passed the origin audit after restoration.

The Lab's exact optional metrics crate is required by the diagnostic counter feature. The verifier checks its declaration and resolves four shipping configurations as well as the counter-enabled Lab. Both the normal window and floating panel now forward the native accessibility focus query to the content view. The test opens the panel over a main window and focuses its input after mounting. The external observer reported `AXTextField | RustUI release focus` for each. The formatter also detected stale integration-test paths in the owned Kit manifest. Its test target now uses the shipped crate’s integration entry point, including all nine modules.

The first repaired checkout, `b76eb2910cb59ab744e520aa8df898844692bdc6`, passed the shared native verifier, external focus check, workspace formatting, library and integration tests, smoke story and packaged launch. The source test suite still found 23 errors when historical fixtures tried to reverse their patches against newer formatted bytes or newer Cargo wiring. The follow-up gives those fixtures the exact earlier bytes by reversing the approved release patch in a temporary directory. All 34 focused fixture tests then passed, including the hash-tampering and round-trip checks. The historical hashes and assertions remain intact.

On that clean revision the complete local native packaging recipe exited 0, selected the optimized Playground, found zero notice gaps across 442 packages and produced the app bundle. The separate work-count fixture still expected the previous Cargo catalog bytes. Its diagnostic patch was rebased by replaying the original 26 files, preserving the counter changes and incorporating the approved formatting. The replacement lives only under `patches/proposed` and applies in the disposable test fixture. The release stacks exclude it. Both directions reproduce the fixture’s exact file hashes.

CI-equivalent local run on the owner's Mac — not a remote CI pass; self-hosted runner not registered; rerun both jobs on this commit when the runner is available. The two local recipes run `verify-ci-checkout.sh`, the registered-story test and `smoke-playground.sh`, and `verify-release.sh macos`. The latter checks native accessibility, builds and tests the workspace, verifies the optimized executable and dependency notices, and packages the Playground only after all preceding checks pass.

### Clean candidate release checks

CI-equivalent local run — not a remote CI pass. The owner's Mac tested detached commit `91caabb700cae664b7e2f3099dc8e269ec77877c` with the workflow defaults. Both job checkout checks passed. No self-hosted runner was registered.

| Check | Outcome |
| --- | --- |
| Native smoke recipe | The Playground story test passed. The temporary packaged Playground ran for 10 seconds without a new crash report. |
| Shared approved source verification | Both locked Cargo graphs, approved Kit, Fast replay, owned mirrors, and the corrected cosmic-text verifier passed. The origin and dependency-boundary checks failed. |
| Dependency boundary | `rustui-lab` directly declares optional `gpui-pre-bench-metrics = 0.3.12` for `p2-counters`. The existing rule rejects that declared dependency. |
| Vendor origins | 632/968 packages matched on the Mac. Independent HTTPS lookups of the crates.io index confirmed all 968 archive checksums across 776 names. See the [per-package results](../scripts/data/v060-vendor-catalogs.tsv). |
| Native accessibility | The fixture built. Both AX observers expected the named focused text input and received an `AXWindow` with an empty title and description. |
| Workspace-wide formatting | `cargo fmt --all -- --check` reported formatting differences in 28 GPUI mirror files and could not resolve `gpui/src/fast/rounded_clip_fixtures.rs` from the Apple layer tests. |
| Compilation and tests | Workspace all-target and path-consumer checks passed. Library tests had 1,879 passed and 7 ignored. All 75 integration tests passed. The macro doctest invocation exited 0 with no cases. |
| Optimized artifact and notices | The optimized Playground built, the executable selection and checkout-path checks passed, and 442 packages yielded zero unresolved notice gaps. The release recipe exited 1 before creating a release package. |
| Full `scripts/check.sh` | Exit 0. Across all test groups, 1,879 passed, 7 were ignored and 0 failed. The scripted work budgets and their forced-failure controls also passed. Strict Clippy accepted the corrected dialog assertion. |
| Fresh external Git consumer | A fresh project pinned its RustUI Git dependency to `91caabb700cae664b7e2f3099dc8e269ec77877c`, resolved dependencies, built and ran. It reported G5 profile on, display sync on, damage off, refresh-slot coalescing off, borrow-text on and cheap-first on. The harness exercises two public selectors and compiles the four private default selectors from the resolved sources. |
| Source recipe | `./scripts/verify-release.sh source` exited 0, including 799 Python tests. The separate shared release verification above still failed. |

[Remote source CI on this candidate](https://github.com/abouzoubaa/rustui/actions/runs/46914154150/job/143577366550) failed at both the dependency boundary and vendor audit. The remote audit also encountered LFS pointers for cosmic-text fonts and test images, giving 337 failed packages remotely. A fresh fetch into an empty LFS store retrieved all 34 tracked objects. The workflow now requests LFS content in all three checkouts and still checks the materialized file bytes.

## First native verifier maintenance run on the release branch

In the worktree based on main `f762a1c5e`, `CARGO_TARGET_DIR="$HOME/.cache/rustui-target" ./scripts/verify-release.sh macos` exited 1. The failing command was `python3 scripts/apply_cosmic_bidi_initial_span_patch.py --check`. It reported `pristine upstream checksum metadata changed`. This was a pre-merge local verification run. The [verifier inventory](../scripts/historical/README.md) maps the previous recipe to the shipped dependencies, behavioural tests and outstanding evidence.

| cosmic-text 0.19.0 input | Approved SHA-256 | Worktree comparison |
| --- | --- | --- |
| Initial bidi span patch | `25e91c7a89f5963c4e93b8203bdf4a20025248e6d40f2858f9695599eb7e07ce` | Exact match |
| Patched `src/shape.rs` | `6d183b0243467f7033d32ae61d7bba44c34da9fa4b3cecf514962e5207dc681b` | Exact match |
| `.cargo-checksum.json` | `bc591ed045e132d9d1cea4c3c6e0957191a1634ea5abf8690227072e39ac1b8f` | Actual SHA-256 `98eab800236bf1f87e243eceee33317beb8bd984fefe274d05a181920acc57fd` |

The catalog changed in [the Kit 0.8 integration](https://github.com/abouzoubaa/rustui/commit/d5de1825ea65db9ffad0e36ae70c1b52685306a1). Comparing it with the preceding revision shows the same package checksum and the same digest for every previously listed file. The new catalog includes `.gitattributes` and `.gitignore` and omits the former `$comment` field.

Both Cargo graph preflights passed. The preflight unit suite passed all three tests, including rejection of a stale verifier reference. The focused control suite passed 15 tests on the shipped Fast and Kit crates. The native focus example built and its Swift observer type-checked. The release command stopped before running that observer, the remaining behavioural checks and packaging. The post-merge job recipes and external-consumer release checks remain pending.

## Release toolchain correction

All three native release tools are selected by the [repository toolchain helper](../scripts/pinned-toolchain.sh). With Homebrew rustc 1.97.1 first on PATH, the corrected story command passed its one test using Cargo, rustc and rustdoc 1.100.1. An external test fixture checked all three commands from a build script and a doctest. A simulated version mismatch in each tool was rejected before the build started.

The two release job recipes require this evidence label: **CI-equivalent local run on the owner's Mac — not a remote CI pass; self-hosted runner not registered; rerun both jobs on this commit when the runner is available**. The corrected main run and the earlier compiler-selection failure are recorded separately below.

## Native release checks on the corrected main commit

CI-equivalent local run on the owner's Mac — not a remote CI pass; self-hosted runner not registered; rerun both jobs on this commit when the runner is available.

Tested [main merge `f762a1c5e4953dcf242bed53850b019a96a8981f`](https://github.com/abouzoubaa/rustui/commit/f762a1c5e4953dcf242bed53850b019a96a8981f) after [main source CI](https://github.com/abouzoubaa/rustui/actions/runs/46804781636) passed. Both native recipes use the [workflow at that revision](https://github.com/abouzoubaa/rustui/blob/f762a1c5e4953dcf242bed53850b019a96a8981f/.github/workflows/ci.yml) and its default build inputs. Each job uses a separate checkout from origin. `EXPECTED_SHA` identifies the merge above. Homebrew Rust 1.97.1 was first on the incoming PATH. The release preflight selects Cargo, rustc and rustdoc 1.100.1.

| Job | Local command | Exit | Output or result |
| --- | --- | ---: | --- |
| Native smoke | `git clone --no-checkout --reference-if-able "$REFERENCE" https://github.com/abouzoubaa/rustui.git "$CHECKOUT"` | 0 | Cloned the remote repository. |
| Native smoke | `git checkout --detach f762a1c5e4953dcf242bed53850b019a96a8981f` | 0 | HEAD is now at f762a1c5e Merge pull request #216 from abouzoubaa/codex/v060-release-evidence |
| Native smoke | `./scripts/verify-ci-checkout.sh "$EXPECTED_SHA"` | 0 | Clean checkout at the required SHA. No output. |
| Native smoke | `. scripts/pinned-toolchain.sh && pinned_cargo test -p rustui-playground --lib every_registered_story_mounts_draws_and_exposes_its_title --locked --offline` | 0 | test result: ok. 1 passed; 0 failed; 0 ignored; 0 measured; 271 filtered out; finished in 1.72s |
| Native smoke | `scripts/smoke-playground.sh` | 0 | Playground smoke passed: temporary app stayed running for 10 seconds with no new crash report. |
| Native build and package | `git clone --no-checkout --reference-if-able "$REFERENCE" https://github.com/abouzoubaa/rustui.git "$CHECKOUT"` | 0 | Cloned the remote repository. |
| Native build and package | `git checkout --detach f762a1c5e4953dcf242bed53850b019a96a8981f` | 0 | HEAD is now at f762a1c5e Merge pull request #216 from abouzoubaa/codex/v060-release-evidence |
| Native build and package | `./scripts/verify-ci-checkout.sh "$EXPECTED_SHA"` | 0 | Clean checkout at the required SHA. No output. |
| Native build and package | `./scripts/verify-release.sh macos` | 1 | error: [Errno 2] No such file or directory: '/private/var/folders/t3/sszszn6s4xl0q_5x3rr0c_800000gn/T/rustui-v060-pinned-jobs-lcoqaveh/macos-and-web-builds/vendor/gpui-pre-0.3.9/Cargo.toml' |

The checkout commands use the local Git object database as the optional reference and a fresh directory for each checkout.

The native build recipe exited 1 on its first verifier, `python3 scripts/apply_gpui_tree_accessibility_series.py --verify`. That verifier requires `vendor/gpui-pre-0.3.9/Cargo.toml`. The tested tree contains `vendor/gpui-pre-0.3.12/Cargo.toml` and lacks the required 0.3.9 manifest. The failure occurred before the optimized package was built. Release execution stopped before either external consumer check, the tag or publication.

## First release attempt on the PR #215 merge

**CI-equivalent local run; self-hosted runner not registered.** On 2026-12-02 the local Mac ran the smoke recipe from the [workflow at the merge commit](https://github.com/abouzoubaa/rustui/blob/e22a45122e9a78f18627f445f5079e48a157f3c1/.github/workflows/ci.yml). The selected revision was `e22a45122e9a78f18627f445f5079e48a157f3c1`, the two-parent merge of [PR #215](https://github.com/abouzoubaa/rustui/pull/215). The workflow used its default build inputs. The [PR source job](https://github.com/abouzoubaa/rustui/actions/runs/46794483432) passed. The [main push job](https://github.com/abouzoubaa/rustui/actions/runs/46798395708) was queued at the local stop.

| Job step | Command | Exit | Output |
| --- | --- | ---: | --- |
| Fresh checkout | `git clone --no-checkout --reference-if-able "$REFERENCE" https://github.com/abouzoubaa/rustui.git "$CHECKOUT"` | 0 | Cloned from origin. Git declined the optional object reference because it was a linked checkout. |
| Select merge | `git checkout --detach e22a45122e9a78f18627f445f5079e48a157f3c1` | 0 | `HEAD is now at e22a45122 Merge pull request #215 from abouzoubaa/codex/v060-release` |
| Verify trusted checkout | `./scripts/verify-ci-checkout.sh e22a45122e9a78f18627f445f5079e48a157f3c1` | 0 | No output. HEAD matched and the checkout was clean. |
| Render every registered Playground story | `rustup run 1.100.1 cargo test -p rustui-playground --lib every_registered_story_mounts_draws_and_exposes_its_title --locked --offline` | **101** | Cargo rejected the compiler before executing tests. |
| Smoke the packaged Playground | `scripts/smoke-playground.sh` | — | Unrun after the story step failed. |
| macOS build job | `./scripts/verify-ci-checkout.sh "$EXPECTED_SHA"`, then `./scripts/verify-release.sh macos` | — | Job unrun under the owner's stop rule. |

Here `REFERENCE` denotes the release worktree and `CHECKOUT` a fresh temporary directory. The trusted-checkout step had `EXPECTED_SHA` set to the merge revision. The exact story-step diagnostic was:

```text
error: rustc 1.97.1 is not supported by the following packages:
  rustui@0.6.0 requires rustc 1.98.0
  rustui-core@0.6.0 requires rustc 1.98.0
  rustui-i18n@0.6.0 requires rustc 1.98.0
  rustui-macros@0.6.0 requires rustc 1.98.0
  rustui-playground@0.6.0 requires rustc 1.98.0
```

A read-only version check after the failure showed Cargo 1.100.1 and an unset `RUSTC`. In the environment inherited by Cargo, `rustup run 1.100.1 sh -c 'command -v rustc && rustc --version'` resolved `/opt/homebrew/bin/rustc` and printed `rustc 1.97.1 (8bab26f4f 2026-07-14) (Homebrew)`. The gate stopped before either external-consumer release check, tagging or publication.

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
| Timing on approved sources | Five separately launched A/A controls qualified. Each ceiling uses the five-run median plus the larger of the original A/A margin and 1.5 × the between-run range. The independent sixth gate passed all 28 release ceilings. The earlier gate measured 0.8364 ms for string close against 0.8240 ms on the identical executable. [Calibration, controls and gate readings](perf/P3b-timing-budgets.md). |
| Consumer and source CI | A fresh external Cargo project resolved RustUI, Kit and the native Fast crates from the release branch without workspace patch overrides. It checked the exported profile and refresh-slot selectors and compiled the four private selectors from the resolved sources. All six defaults matched the table. Local approved-only source verification passed, including 788 verification tests. Remote source CI is tracked on the [release PR](https://github.com/abouzoubaa/rustui/pull/215). |

The headless Enter and text-borrowing measurements describe editor processing and allocation traffic. The unqualified native Enter pair, including the eleven unclassified scene differences, supplies no release latency or visual evidence. [Enter adoption evidence](perf/P4-4-enter.md)

## Owner checks

Windowed display sync off still needs a tearing, power and physical-keyboard session. Damage tracking still needs an owner power comparison. Refresh-slot coalescing still needs real trackpad evidence. These experiments stay opt-in. [Owner session](perf/G5-owner-session.md) · [Refresh-slot comparison](perf/P2-3-refresh-slot-coalesce.md)

The [performance playbook](perf/PLAYBOOK.md) describes how to repeat the measurements and recalibrate the budgets on a new platform. Publishing and tagging require the owner's release decision.
