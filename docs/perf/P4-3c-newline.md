# P4-3c newline CPU diagnosis

On the 10,000-line Rust fixture with borrowed text enabled, an Enter key used 6.18–6.23 ms of Immediate process CPU. The same build's realistic warm key sequence used 0.440 ms/key. The measured cause is GPUI Kit's synchronous Tree-sitter syntax-context lookup for smart indentation.

## Method

Run the release headless Lab benchmark with `typing-newline 40`. The positions are at the first function, the middle function and EOF. Warm each identical starting editor before dispatching Enter. The fixture verifies the owner value, editor value and painted revision and drains runnable work after each key. Use the plain release build with symbols for sampling. Collect work counts and allocations in a separate counting build.

The profile sampled at 2,000 Hz for 180 keys per position. Restrict on-CPU samples to the Lab PID and the Immediate intervals recorded by `HEADLESS_NEWLINE_CLOCK` and `HEADLESS_NEWLINE_INTERVAL`. Self time below is sampled CPU divided by 180. The timing table is from the separate 40-key unprofiled run per position.

| Position | Immediate CPU ms/key | Total CPU ms/key | Immediate CPU sampled under parser, ms/key |
|---|---:|---:|---:|
| Start | 6.194 | 8.550 | 5.084 |
| Middle | 6.181 | 9.352 | 5.144 |
| End | 6.228 | 8.778 | 5.100 |


## Work and allocations per key

Counts and allocations cover Total through completion of runnable work. The Rust columns are exact counting-allocator requests and requested bytes. The C/native medians are the observed system allocator calls and requested bytes after subtracting the Rust totals. Calls outside the intercepted allocation APIs are outside that column's coverage.

| Position | Scenes | Views | Layout nodes / leaves / dirty | Prepaint calls | Full injections / full-file highlights | Rust requests / bytes | C/native requests / bytes |
|---|---:|---:|---:|---:|---:|---:|---:|
| Start | 3 | 12 | 60 / 1 / 4 | 101 | 0 / 0 | 3,711 / 3,813,377 | 28,647.5 / 2,702,790 |
| Middle | 5 | 16 | 96 / 1 / 4 | 161 | 0 / 0 | 6,295 / 5,728,656 | 29,085.5 / 2,747,154 |
| End | 4 | 14 | 66 / 0 / 0 | 104 | 0 / 0 | 4,483 / 4,534,944 | 28,602.0 / 2,705,234 |


Each edit changed the buffer, wrap and display counts from 10,000 to 10,001, with zero folded ranges in every capture. Each affected line had one visible row before the edit and its two replacement lines had one row each afterward. Kit's incremental splice replaces one old wrap row with two, retaining the suffix. With no active folds the display map updates its identity-projection count without rebuilding row storage. The count of rows replaced follows the splice code and the measured before/after rows. See [TextWrapper::update_lines](../../crates/rustui-gpui-base/src/input/editor/display_map/text_wrapper.rs#L723) and [DisplayMap::rebuild_fold_projection](../../crates/rustui-gpui-base/src/input/editor/display_map/display_map.rs#L280).

## Top 15 Immediate self-time symbols per position

The entries show sampled µs/key and rank. TS means the pinned Tree-sitter runtime under `vendor/tree-sitter-0.27.1/src`. Rust grammar means `vendor/tree-sitter-rust-0.24.0/src`. File locations for the linked C functions come from their definitions. The standard system allocator image exposed an address without a function name for one row.

| Function | File | Start µs (rank) | Middle µs (rank) | End µs (rank) |
|---|---|---:|---:|---:|
| `ts_parser_parse` | `TS parser.c:2124` | 1252.9 (1) | 1307.7 (1) | 1209.4 (1) |
| `ts_stack_push` | `TS stack.c:512` | 539.6 (2) | 649.1 (2) | 607.9 (2) |
| `ts_lex` | `Rust grammar parser.c:8157` | 482.8 (3) | 502.3 (3) | 505.0 (3) |
| `stack__iter` | `TS stack.c:324` | 429.3 (4) | 441.4 (4) | 455.1 (4) |
| `ts_subtree_summarize_children` | `TS subtree.c:349` | 390.9 (5) | 353.8 (6) | 378.1 (5) |
| `ts_lexer__advance` | `TS lexer.c:261` | 327.5 (6) | 368.1 (5) | 375.0 (6) |
| `ts_subtree_new_node` | `TS subtree.c:492` | 230.7 (7) | 202.8 (7) | 201.2 (8) |
| `ts_parser__reduce` | `TS parser.c:937` | 229.9 (8) | 183.0 (8) | 222.0 (7) |
| `stack_node_release` | `TS stack.c:90` | 160.2 (9) | 79.9 (11) | 103.7 (11) |
| `ts_stack_renumber_version` | `TS stack.c:676` | 100.4 (10) | 63.1 (14) | 64.6 (14) |
| `_platform_memmove` | `libsystem_platform.dylib` | 98.6 (11) | 107.4 (10) | 119.3 (10) |
| `ts_subtree_release` | `TS subtree.c:578` | 91.1 (12) | 127.4 (9) | 135.7 (9) |
| `ts_subtree_new_leaf` | `TS subtree.c:166` | 81.4 (13) | 66.2 (12) | 67.6 (13) |
| `pop_count_callback` | `TS stack.c:525` | 52.8 (14) | — | 59.4 (15) |
| `0x339c0` | `libsystem_malloc.dylib, unresolved symbol` | 52.5 (15) | 63.2 (13) | — |
| `ts_subtree_array_remove_trailing_extras` | `TS subtree.c:93` | — | 60.3 (15) | — |
| `set_contains` | `Rust grammar tree_sitter/parser.h:155` | — | — | 72.9 (12) |


## Cause and ownership

[InputBaseState::enter](../../crates/rustui-gpui-base/src/input/base/state.rs#L2497) asks for syntax context before checking whether the cursor is between a bracket pair. For this fixture's cache miss, [TreeSitterSyntaxContext::context_at](../../crates/rustui-gpui-component/src/input/syntax_context.rs#L77) starts a synchronous parse with no previous tree and a nominal 5 ms budget. That parser call accounts for 5.08–5.14 ms of Immediate CPU per key at every position. Its work is separate from the background highlighter counted by P3a. Kit owns the check and its cache. The [Stage R ticket](../stage-r/R-BACKLOG.md#r-syntax--coalesce-syntax-work-by-revision) sets the acceptance gate at newline Immediate CPU within 2× an ordinary key.
