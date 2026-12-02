# Measuring a RustUI platform port

Start by choosing what the user will actually do and what completes the operation. A presented caret, an appended log row and a completed parse need different end points. Keep a plain release binary for timing and a separate instrumented binary for attribution. Record their source revision, compiler, switches, input sequence, window and drawable sizes, refresh policy, warmup and power state. [Measurement rules](MEASUREMENT_RULES.md)

## Start with a control

1. Freeze each binary. Replay the same input stream from the same application state. Begin with two copies of the identical binary. A noisy A/A control cannot qualify an A/B result.
2. For native relative comparisons, warm each arm once. Alternate adjacent 20-second blocks in AB, BA order for ten pairs. Measure background load before and during each block, preserving process identities and cumulative CPU deltas. Use the documented ceiling and balance rule. Save the top processes and any discarded pair. An absent counter is missing data. Exclude measured and harness processes from background, and report compositor and kernel separately.
3. Drive input from a separate process. Timestamp native handling, scene build, GPU completion and presentation on a validated common clock. Associate a visible edit or position version with the frame actually displayed. Record superseded versions, backward motion and skipped presentations.
4. Report total process CPU/s, CPU per operation and per built frame alongside build and presentation counts. A faster frame can still cost more CPU when the app builds extra frames. Use the deciding metric and verdict prescribed for that experiment. Battery claims require a power measurement. [External input driver and comparison rules](MEASUREMENT_RULES.md)

## Keep three different checks

| Check | Procedure | What a failure tells you |
| --- | --- | --- |
| P3a work counts | Inject events into the actual editing, layout and painting path. Count work for realistic typing, blink, hover, scroll, drag and append. Include negative controls. Run in CI. | A code or fixture change altered work counts. Inspect the cause before changing a budget. |
| Warm headless timing | Reset once per batch outside the timers. Replay identical successive keys. Immediate ends at the first built scene showing the edit. Total includes the key's worker and observer work, drained before the next key. Record process CPU and p10 wall time separately. | Local work became more expensive. Inspect the affected phase and confirm the identical-binary control. |
| Native visual and timing checks | Trace versions through real input, rendering, compositor and display. Compare the captured pixels, missed refreshes and presented positions with the scene oracle. | The user can see stale, missing or irregularly spaced output even when headless counts and timings pass. |

The P3b absolute gate belongs to a specific reference host, OS, power mode, compiler and shipping configuration. Recalibrate after a default, toolchain or relevant build change. Measure each rare edit directly. Preserve the previous calibration. An unstable A/A gets one retry. A qualified regression is final. An uncalibrated or inconclusive result supplies no timing pass. [Work counts](P3a-budgets.md) · [Timing budgets](P3b-timing-budgets.md)

## Lessons from the macOS port

- An input driver that spins inside Lab charges event generation to the app. Move it out of process before interpreting CPU or energy.
- Repeatedly undoing the previous keystroke rewards reuse of a benchmark artifact. Use realistic successive edits and separately measure the costly cases, including Enter and closing a comment or string.
- Idle-machine thresholds alone did not establish arm comparability. Measure load during each arm, match the arms, and require a stable identical-binary result. Keep single-run profiling separate from a performance verdict.
- Compare like content, font, scale, visibility, submission rate and launch policy in reference apps. Different clocks can make the same presentation appear faster. On macOS retain the shared screen clock for comparisons across display-sync modes.
- Count submissions and total CPU as well as frame-build cost. Attribute worker CPU to the initiating edit even when it completes after the first visible frame.
- Tree-sitter's `tree.edit` adjusts positions. A valid tree for new text needs a parse at the corresponding revision. Changed syntax ranges measure changes to output structure. Measure parser work separately. [Syntax backlog](../stage-r/R-BACKLOG.md)
- Old timing ceilings survived an editor-default change until the rare fixtures were replayed. Bind a calibration to the configuration it actually measured and recheck the release build after patch promotion.

## What each platform must establish

Reuse the deterministic workloads, version tags, headless timers, A/A method and count oracles on Windows, Linux, iOS, Android and Wasm. Re-establish the native input route, pacing and presentation evidence on each port. Check the clock origin, clock conversion, visibility, compositor buffering, variable refresh and screen-capture overhead on the target device. Record unobservable stages explicitly.

| Platform | First native evidence to establish |
| --- | --- |
| macOS and iOS | AppKit or UIKit event delivery, display-link scheduling, Metal completion and actual presentation. Validate any screen observer against display timestamps on the device. |
| Windows | Native input delivery, swap-chain submissions and displayed frames. Correlate compositor presentation with the input version. |
| Linux | The active window system and compositor, frame callbacks and presentation feedback. Calibrate separately when compositor or driver changes. |
| Android | Platform event delivery, Choreographer callbacks and compositor frame timing on physical hardware. |
| Wasm | Browser event delivery and animation callbacks. Establish what display evidence the host exposes before assigning an input-to-screen latency. |
