# Stage R backlog

Use the warm typing benchmark for per-key work and the native checks for interaction and presentation. Each ticket needs measured before-and-after evidence on the same workloads.

## R-DOC — One document model

**Goal.** Keep one authoritative rope per document. Share versioned immutable snapshots between the editor, the owner binding, and the syntax worker.

**Scope.** Publish each edit as a transaction with its range, inserted and deleted text, and revision. Materialize the full string only when a caller explicitly requests it. Use revision checks to detect stale work and avoid whole-document equality checks. Route external changes, undo and redo, IME composition, Unicode edits, selection, read-only enforcement, and observer delivery through the same model. Preserve observer order and the editor's existing text and selection behavior.

**Acceptance.** An ordinary key makes zero whole-document copies. Trace allocation sites and compare the same local edit at several document sizes. Requested bytes per key must scale with the edit and the data structures it touches. Cover external replacements, undo and redo, IME commit and cancellation, multibyte and grapheme boundaries, selection, read-only enforcement, and observer delivery with behavior checks.

**Why the fork.** Kit's `InputState::value()` exposes a materialized value while RustUI's binding macro clones the owned document. Removing both paths requires a coordinated change to Kit's edit and snapshot interfaces and RustUI's binding semantics.

## R-SYNTAX — Coalesce syntax work by revision

**Goal.** Apply colouring asynchronously for the current document revision and reduce duplicated parsing work.

**Scope.** Coalesce pending edits by revision. Keep one newest pending revision per document while work is running, and apply a result only when its revision still matches. Retain parse scratch across edits where the parser supports it. Separate ordinary edits from comment and string delimiter edits. Use the parser's invalidation information when delimiters legitimately change a large region.

**Measurement split.** Keep separate cases for opening and closing block comments and strings. The [Rust edit matrix](../perf/P4-3b-experiments.md#edit-matrix-results) found suffix-wide changes for block comments. String closes were costly even when Tree-sitter reported a short changed range. Track changed ranges, input-read coverage and worker completion separately. Include a newline control so a layout or input-path cost is visible independently of syntax invalidation.

**Acceptance.** Compare ordinary edits and delimiter edits independently. Report parse requests, completed parses, discarded results, allocation bytes, and Immediate and Total CPU and wall time per key for each group. The input path does zero colouring work. Stale colour results applied must equal zero. Output after the worker settles must match a full parse on the same revision, including paired delimiter insertion and deletion.

**Why the fork.** Revision scheduling, scratch ownership, and publication of styled ranges live in the Kit editor and highlighter integration. A caller of the existing editor API cannot govern those lifetimes or validate revisions at the result publication boundary.

## R-RENDER — Reuse render buffers

**Goal.** Reduce per-frame allocations in prepaint and scene construction.

**Scope.** Reuse capacity across frames for prepaint data, scene primitives, sprite gathering and sorting, and highlight style arrays. Specify capacity limits and release reusable storage when the view or document closes.

**Acceptance.** Use matched warm-benchmark runs to report allocation requests, requested bytes, and Immediate and Total time per key. Preserve scene correctness and P3a work counts. Live heap may rise by at most 2 MB across ten equivalent warm batches, and the close-and-drain check must show storage is released. Pass the native drag and scroll screen oracles and compare native frame timing on matched captures.

**Why the fork.** GPUI owns prepaint and the primitive and sprite buffers. Kit owns highlight style arrays. Their lifetimes and reuse points require changes inside those implementations.
