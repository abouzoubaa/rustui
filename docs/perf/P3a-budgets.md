# P3a · Work-count budgets

These tests protect **work counts**. Visual smoothness and latency remain covered by the screen oracle, the 300-step scene tests and the later P3b timing budgets.

The budget runner starts a separate Lab unit-test process for each workload and each negative case. It uses the default G5 profile with display sync on and damage off. The test window delivers scripted keys, mouse moves and wheel steps directly through GPUI. Log appends call the same application update used by Lab playback. The caret uses the test scheduler’s clock. Each virtual refresh reaches the normal frame-request callback. The window uses software test fixtures for display phase and scene admission.

## Metrics

The baseline and its provenance live in [perf/budgets.toml](../../perf/budgets.toml). Exact counts compare integer totals over all declared operations. The fixture also checks the minimum and maximum frame builds per operation where specified. Allocation budgets allow 15% growth over the recorded allocation count and requested bytes for the same 200 keys. Allocation samples bracket only the workload and include its executor work and the diagnostic counters.

For the layout budget, GPUI counts unique uncached bounds computed per frame. The two companion measures are unique Taffy leaf callbacks and dirty nodes observed before the solver. A dirty-node count can include nodes that the solver does not revisit. The hover counter counts requested RustUI row builds. For scroll and drag, unchanged scene geometry and backwards motion are checked separately from the frame and primitive budgets.

`scripts/check.sh` runs the positive suite and forces an additional operation in each negative case. The budget checker separately verifies that incrementing every exact metric or crossing either allocation limit triggers the named failure. Source CI invokes the same script. Run the fixture only in its diagnostic configuration. No screen recording, sleep-based event delivery or native OS input is required.


## Recorded baseline

| Workload | Operations | Observed work |
| --- | ---: | --- |
| Typing | 200 | 223 frames (1–3 per key), 452 view renders, 4,048 uncached bounds, 2 computed leaves, 8 dirty layout nodes, 6,764 prepaints, 0 full injection queries, 0 full-file highlight passes |
| Typing allocations | 200 | 379,800 allocations and 731,829,289 requested bytes before tolerance |
| Caret blink | 20 | 20 frames and 40 view renders, limited to the input and host |
| Hover | 100 | 2,700 list row builds |
| Scroll, each arm | 200 | 200 frames, 6,716 primitives, maximum 34 primitives per frame, zero backward positions |
| Drag, each arm | 300 | 300 frames, 2,400 primitives, maximum 8 primitives per frame, zero backward positions |
| Log append | 100 | 3,361 row builds |

The test reuses the Lab counting allocator alongside the existing diagnostic GPUI counters. The allocator's transitive registry packages expect two upstream lockfiles that Git excludes from the vendored directories. The diagnostic command supplies the original bytes from the checked-in fixtures after checking their existing vendor hashes. The source directory used by normal workspace checks remains untouched.
