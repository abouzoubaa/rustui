# P4-2 CodeEditor allocations

The borrowed-text CodeEditor adapter compares the native rope with the owner value and materializes a single owned string when the binding needs a write. Set `RUSTUI_P4_EDITOR_BORROW_TEXT=0` to use the copy path. It does not change the binding API, observer order, highlighting, or rendering.

Use the `typing` workload from the [headless benchmark guide](P4-headless-bench.md) to compare the switch settings. Keep the allocation-counting executable separate from the timing executable. The allocation count and byte totals in the Lab work budgets describe the 200-key fixture. The first-key release benchmark uses a fresh document for each operation, so the two allocation totals have different denominators.

To inspect retention, run the release headless executable with `typing-retention 1000` in separate processes for each setting. This path keeps one document open, verifies the resulting text, closes the document, and drains pending tasks. The three process CPU snapshots identify the warmed document, the live document after 1,000 keys, and the state after teardown. Use a memory observer to sample those boundaries. Keep the observer out of scored timing runs.

The owner adopted the allocation change after the [warm benchmark](P4-3b-experiments.md#recommendation). ThinLTO and the system allocator stay in the standard build. See [PR #207](https://github.com/abouzoubaa/rustui/pull/207) for the full allocation-site ranking, retention measurements, timing, and allocator trial.
