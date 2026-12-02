# P4-4 — Enter syntax lookups

`RUSTUI_P4_ENTER_CHEAP_FIRST=1` checks for an adjacent matching bracket pair and for line indentation triggers before asking Kit for syntax context. The owner adopted this path as the default. Set `RUSTUI_P4_ENTER_CHEAP_FIRST=0` to restore the original lookup order. Smart indentation, bracket splitting and the provider's parse budget are unchanged. The candidate is a hashed, reversible Kit patch applied to the owned and vendored copies.

## Method

The release benchmark uses the 10,000-line CodeEditor fixture with the shipping G5 profile, display sync on and damage off. `typing-enter-warm 2000` runs 2,000 Enter presses at each starting position in batches of 200 successive edits. `typing-warm 2000` runs the shared realistic typing sequence from the same starting document in both arms. Each batch starts in a freshly opened and warmed editor. The Immediate sample stops when the updated text is in a built frame. The Total sample includes completion of the key's background work before the next key. CPU is process user plus system time. These are headless measures of editor work.

The identical-binary A/A control must be within ±3% on median CPU per key and p10 wall time for both timers. Qualified workloads use three adjacent pairs in AB, BA, AB order. A GAIN requires both metrics to improve by at least 3% in every pair. Counting and timing use separate release executables. The diagnostic driver explicitly activates the syntax counters around an individual key. Each batch checks the native editor, bound owner text and final scene.

## Step 1 results

Start is the beginning of line 2, middle is the start of `fn block_250()`, and end is EOF. These are the same positions as the P4-3c diagnosis. All four A/A controls qualified on the final build. CPU columns are medians of batch CPU per key across the three paired runs.

| Workload | Timer | A/A CPU / wall | CPU ms off → on | p10 wall ms off → on | AB, BA, AB CPU / wall | Verdict |
| --- | --- | --- | ---: | ---: | --- | --- |
| Start | Immediate | -0.04% / -0.02% | 5.6609 → 0.2054 | 5.5305 → 0.1708 | -96.27% / -96.91%; -96.40% / -96.92%; -96.37% / -96.90% | GAIN |
| Start | Total | +0.36% / +0.16% | 7.5076 → 2.1317 | 7.2089 → 1.8882 | -71.28% / -73.52%; -71.77% / -73.81%; -71.61% / -73.86% | GAIN |
| Middle | Immediate | -0.06% / +0.06% | 5.6782 → 0.2174 | 5.5456 → 0.1829 | -96.13% / -96.70%; -96.17% / -96.70%; -96.17% / -96.69% | GAIN |
| Middle | Total | +0.10% / +0.17% | 7.7181 → 2.3125 | 7.3827 → 1.9872 | -69.85% / -73.08%; -70.10% / -73.18%; -70.04% / -73.07% | GAIN |
| End | Immediate | -0.18% / -0.02% | 5.6560 → 0.1955 | 5.5220 → 0.1573 | -96.53% / -97.16%; -96.54% / -97.15%; -96.57% / -97.14% | GAIN |
| End | Total | -0.19% / +0.05% | 7.1602 → 1.7973 | 6.8907 → 1.5301 | -74.85% / -77.76%; -75.00% / -77.87%; -74.90% / -77.75% | GAIN |
| Realistic | Immediate | +0.09% / +0.90% | 0.4256 → 0.3485 | 0.2928 → 0.2935 | -20.55% / -0.93%; -17.69% / +0.70%; -12.57% / +0.85% | INCONCLUSIVE |
| Realistic | Total | +0.43% / +0.47% | 1.7093 → 1.6396 | 1.0635 → 1.0657 | -6.20% / -0.60%; -3.81% / +0.22%; -0.75% / +1.46% | INCONCLUSIVE |

Within realistic typing, the 30 Enter samples per arm and run fell from 5.879 to 0.385 ms Immediate and 7.590 to 2.031 ms Total. The rest of the sequence had 0.343 ms Immediate CPU with the flag off. This subset is descriptive. The scored whole sequence is INCONCLUSIVE because its p10 wall time did not improve by the required 3%.

| Workload | Enter samples | Lookup share off → on | Calls / parses / timeouts off → on |
| --- | ---: | ---: | --- |
| Start | 2,000 | 100% → 0% | 4000 / 2000 / 2000 → 0 / 0 / 0 |
| Middle | 2,000 | 100% → 0% | 4000 / 2000 / 2000 → 0 / 0 / 0 |
| End | 2,000 | 100% → 0% | 4000 / 2000 / 2000 → 0 / 0 / 0 |
| Realistic | 30 | 100% → 0% | 60 / 30 / 30 → 0 / 0 / 0 |

Each measured ordinary Enter previously made two provider calls: the first attempted a parse and reached the budget, and the second reused the cached timeout. The candidate needed neither call in these cases. The oracle separately proves that actual bracket, dedent and pending-edit triggers still consult the provider.

### P3a work counts

Both arms matched the realistic fixture's per-key reference. Over 200 keys each arm built 223 scenes, rendered 452 views, computed 4,048 layout nodes and two leaves, marked eight layout nodes dirty, and ran 6,764 prepaints. Each arm had zero full injection queries and zero full-file highlight passes. The diagnostic allocation median per key across 2,000 samples was 1,814 allocations and 1,919,232 requested bytes in both arms.

The repeated-Enter workloads below are diagnostic totals over 2,000 keys. The extra scene builds and prepaints appeared in repeated Enter, while the realistic P3a sequence retained its exact counts. Final text and scene checks passed in every batch.

| Enter position | Scenes | Views | Layout nodes | Leaves | Dirty nodes | Prepaints | Full injection / highlight |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | --- |
| Start | 4,795 → 6,548 | 9,650 → 13,156 | 60,470 → 85,012 | 2,000 → 2,000 | 8,000 → 8,000 | 85,685 → 122,498 | 0 / 0 in both arms |
| Middle | 4,662 → 5,934 | 9,384 → 11,928 | 59,368 → 77,176 | 1,990 → 1,990 | 7,960 → 7,960 | 84,602 → 111,314 | 0 / 0 in both arms |
| End | 2,724 → 4,751 | 5,508 → 9,562 | 29,100 → 49,370 | 0 → 0 | 0 → 0 | 36,848 → 61,172 | 0 / 0 in both arms |

## Why repeated Enter built more scenes

In the original 2,000-key diagnostics, scene builds rose by 37% at the start, 27% in the middle and 74% at EOF. The follow-up captured every scene at the end of `Window::draw` for one 200-key batch per position and mode. It compared each scene with its immediate predecessor and linked extra builds to the callback that invalidated the editor view. A build counts as extra when its ordinal within a key exceeds the off arm's count for that key. The temporary trace changes pacing, so those counts are for attribution.

| Starting position | Scenes off → on, motion enabled | Extra scenes | Scenes off → on, reduced-motion control |
| --- | ---: | ---: | ---: |
| Start | 460 → 502 | 42 | 409 → 409 |
| Middle | 442 → 457 | 15 | 411 → 411 |
| EOF | 250 → 290 | 40 | 211 → 211 |

None of the 97 extra scenes advanced the document, moved the caret, changed the visible text glyphs or their highlight colours, or changed painted line numbers. The editor had already painted the current document revision. The 20 EOF traces with a viewport-range change moved the reported first row by one while leaving the scroll offset and painted glyphs unchanged. Eleven EOF traces also had a difference in the aggregate non-quad snapshot; those differences were left unclassified. In the earlier trace, one additional scene at the start and one in the middle had no detected change in any compared category.

| Position, Enter, scene | Text / caret / highlight / line numbers | Scroll offset | Other visible scene change | Request path |
| --- | --- | --- | --- | --- |
| Start, 57, 175 | Same / same / same / same | −538 pt, same | Track and thumb alpha 0.5725 → 0.5764 | Scrollbar visibility → animation callback |
| Start, 57, 176 | Same / same / same / same | −538 pt, same | Track and thumb alpha 0.5764 → 0.5797 | Scrollbar visibility → animation callback |
| Middle, 17, 77 | Same / same / same / same | −99,738 pt, same | Track and thumb alpha 0.7901 → 0.7972 | Scrollbar visibility → animation callback |
| Middle, 17, 78 | Same / same / same / same | −99,738 pt, same | Track and thumb alpha 0.7972 → 0.8034 | Scrollbar visibility → animation callback |
| EOF, 21, 74 | Same / same / same / same | −199,778 pt, same | Track and thumb alpha 0.6869 → 0.6923 | Scrollbar visibility → animation callback |

The trigger was `Scrollbar::prepaint` in `crates/rustui-gpui-base/src/scrollbar.rs`. It samples visibility with real `Instant::now()` and calls `Window::request_animation_frame` while the fade is running. The callback calls `App::notify` for the editor view before the next build. The repeated-Enter fixture advances its own event and refresh clocks. Removing the roughly 5 ms per-key parse makes more refresh callbacks run before the wall-clock fade completes. The trace recorded 647 animation requests from that scrollbar visibility check. The reduced-motion control disabled those requests and eliminated the entire flag-dependent build count at all three positions. These are scrollbar animation builds, with the text already current. The realistic P3a budgets remain unchanged.

## Smart-indent oracle

The two modes agreed on inserted text and the final cursor in all 19 cases. It covers opening braces, adjacent braces and parentheses, match arms, closures, dedent, comments and strings, positions immediately after opening and closing delimiters, and the start, middle and end of the large document. The pending-edit cases insert a comment or string delimiter and press Enter inside the adjacent braces before queued syntax work completes. Both cases exercise a real lookup. The dedent case uses an explicit Rust indentation rule and removes two of four leading spaces in both arms.

The timeout case puts `/* {} */` at the top of a 60,000-line document and presses Enter between its braces. The probe confirmed one parse attempt reached the 5 ms budget in each arm. The existing provider then returns `Code` and Enter splits the braces inside the comment. The same short comment, without a timeout, gets a single newline. The candidate preserves this existing misclassification.

## Step 2 decision and recommendations

- **ADOPTED by owner.** Enter Immediate CPU fell from 5.68 to 0.22 ms, Total CPU from 7.72 to 2.31 ms, and ordinary Enter lookups from two to zero. All 19 smart-indent oracle cases matched. Realistic Immediate CPU fell 18.1%. The decision uses headless CPU and correctness evidence. The native pair failed load qualification. Neither its latency nor the 11 unclassified non-quad differences in the headless EOF trace contributed to adoption.
- **`RUSTUI_P4_ENTER_EXACT_TREE` — KEEP OPT-IN if developed under R-SYNTAX.** No switch or second arm was implemented. Warm Enter Immediate CPU was 0.196–0.217 ms in the position workloads and 0.385 ms within the realistic sequence, below twice the ordinary-key reference. The separate unscored fresh-context check used 40 isolated Enters per position. Its Immediate CPU medians were 0.722, 0.788 and 0.762 ms with the flag on, below the approximately 0.9 ms trigger for that fixture. All timed ordinary Enter cases made zero lookups with cheap-first enabled.

The remaining syntax-dependent cases still use the existing provider. Its interface receives a rope and an offset. It has no access to edits or the highlighter's successfully parsed revision. The highlighter updates its text and calls `Tree::edit` before parsing. Equality with its text therefore cannot certify an exact syntax tree. Reusing a verified tree would require sharing the last parsed revision and its tree across the Kit editor/provider boundary, or supplying the actual edits for incremental parsing. This is recorded under [R-SYNTAX](../stage-r/R-BACKLOG.md#r-syntax--coalesce-syntax-work-by-revision).
