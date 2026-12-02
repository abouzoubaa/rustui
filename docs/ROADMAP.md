# RustUI roadmap after 0.1.0

## Current priority

**Stage P is closed with v0.6.0.** The [release report](RELEASE-0.6.0.md) records the adopted defaults and the checks that remain with the owner.

**Stage R preparation is next.** Build the upstream-to-spec pipeline first. Then proceed in order through R-DOC (the shared document model), R-SYNTAX (revision-aware parsing and highlighting), and R-RENDER (frame buffer reuse). The [Stage R backlog](stage-r/R-BACKLOG.md) gives the scope and acceptance criteria for each ticket.

## Stages and releases

- A — finish Phase 1 (items 10, 11a stash review, 11b native popups assessment) → 0.2.0
- A2 — DONE: upgraded to GPUI Kit 0.8.1 / gpui-pre 0.3.10; 1,000-row forced-draw median 8.24 ms vs 8.03 ms before. NP-7's macOS crate test is parked until A3 touches that crate.
- A3 — DONE: upgraded to GPUI Kit 0.9.1 / gpui-pre 0.3.12. The final 1,000-row forced-draw median is 8.64 ms vs 8.24 ms on A2; update-only is 4.49 ms vs 4.59 ms. Next on this base: native popups and crates.io, then Stage B.
- F0 — DONE: GPUI Fast 0.1.14 adopted as RustUI’s macOS base in 0.5.0, with owned source mirrors and approved patches. Next: Stage G (damage tracking, macOS), then Stage B (theme engine). Owner native/visual review remains pending (scrolling comparison, R-1 grid).
- G — GPUI Fast damage tracking on macOS/Metal (Phase 4) stays opt-in on `g5-integration`. See [Stage G — later](#stage-g--later).
- B — follows Stage G: theme engine rework (professional, robust; owner-provided materials) → 0.3.0
- C — components: chat bubbles + message list, diff viewer, Markdown/rich text, dock/panel layout, command palette, charts/plots, status bar, time picker, accordion, hover card, kbd, form layout, settings panel, rating, pagination, carousel, attachments, description list, async images + SVG → 0.4.0 Mostly wrap components GPUI Kit already ships (Command, NativeMenu, StatusBar, Message/Bubble/MessageScroller, Diff, Markdown TextView, charts, Dock, TimeField, HoverCard, Rating, Pagination, Carousel).
- D — macOS desktop app features: native menu bar + keyboard shortcut system, clipboard, open/save dialogs, multi-window + window state restore, custom title bar, undo/redo, settings persistence, system notifications, menu-bar extra, drag out to Finder, trackpad gestures → 0.5.0
- E — developer experience: Rust hot reload (research spike first: function hot-patching; fallback: fast rebuild + relaunch with restored state), API docs, getting-started guide, examples, project template, test helpers for apps → 0.6.0 Hot reload: integrate cargo-gpui / gpui-hot (built on Subsecond) instead of a from-scratch spike. Test helpers: evaluate gpui_kit::test.
- F — performance, GPUI Fast track (Phase 3) → 0.7.0 Adopt GPUI Fast (published crate, optional GPUI Kit backend) and measure, instead of re-implementing retained mode and scroll layers. Win back the 1,000-row forced-draw regression in Stage F (GPUI Fast); depends on F0's decision.
- After G: start the UI Studio rewrite on RustUI and finish Chorus, in parallel with the stages below.
- H — localization: French, Arabic, RTL, IME, bidi patches, locale catalog live reload (Phase 2) → 0.9.0
- I — accessibility settings (increase contrast, reduce transparency, text scaling, owner VoiceOver check) + app shipping (code signing, notarization, DMG, auto-update, crash reporting, logging) → 0.10.0
- J — deferred platform 1 (owner starts it explicitly)
- K — iOS (new GPUI platform backend) Build on gpui-mobile (iOS Metal, Android Vulkan); IME, accessibility and lifecycle hooks still need work there.
- L — Windows
- M — Android (new GPUI platform backend) Build on gpui-mobile (iOS Metal, Android Vulkan); IME, accessibility and lifecycle hooks still need work there.
- N — Linux → 1.0

Each stage is split into tickets of at most two hours before work starts.

Work one item at a time; each item becomes a ticket in docs/TICKETS.md before work starts.

## Phase 0 Hygiene

1. Remove retired coordination scripts.
2. Verify third-party licenses and notices.
3. Reconsidered (G0 plan): GPUI duplication stays, guarded by verify_owned_gpui_sources.py; Git-consumer download size is solved by item 18 (crates.io), not by deleting files. Headstart aliases removed in G11; target/headstart directory name kept.
4. Delete merged branches.

## Phase 1 Quality debt (0.2.0)

6. Triage proposed patches (P0) and promote them.
7. Done (R15/R15b): disabled-control focus, dropdown/popover re-enable, popup-menu disabled accessibility and live selection recovery; see docs/DISABLED_AUDIT.md.
8. Done (R20): async task ownership, cancellation, generation-safe restart, error recovery and owner release verified for both public starters; see docs/ASYNC_AUDIT.md.
9. Done (T9R/R26): framework tools reviewed and native live theme reload verified with deterministic rendered-window, recovery and unmount tests; the external adapter remains deferred per docs/TOOLS_REVIEW.md.
10. Done (G10): gallery modules done (103 tests and identical registration-order dump); test locations done (5 Popover and 4 Menu tests); file-drop description done (11 tests, formerly 9); cell-header relation done (actual header NodeIds; 32 grid tests, formerly 31; two GPUI patches promoted).
11. 11a done (S11): old stash, owner presync backup and merged T11 reviewed; no USEFUL recovery items. See [STASH_REVIEW.md](STASH_REVIEW.md). Remaining 11b: review `wip/native-macos-popups`.

<!-- Preserve item 18's number when rendered as Markdown. -->

18. Publish to crates.io after Stage B. Rehearse all packages (package + size + license + consumer build from packaged crates) first, then ONE owner approval, then publish in dependency order.

## Phase 2 Localization

12. Complete French and Arabic catalogs, RTL acceptance, and IME/dead-key checks.

## Phase 3 Performance (GPUI Fast track, 0.3.0)

13. Add benchmarks for scrolling, typing, and dragging.
14. Run measured experiments and adopt only on a clear gain: (a) retained subtree cache and dependency tracking; (b) layout kept across frames; (c) scroll layers; (d) virtual list row reuse; (e) draw-data reuse.

Reference: [GPUI Fast feature delta](archive/tasks/GPUI_FAST_FEATURE_DELTA.md).

## Phase 4 Damage tracking (Stage G)

15. Add GPU damage tracking on GPUI Fast for macOS/Metal, starting with measurement, present hints, and retained damage frames; append-only panels follow with scroll shift. See [the owner’s plan](damage/G_PLAN.md) and [implementation tickets](damage/G_IMPLEMENTATION.md).
16. Use GPUI Fast’s public composition API for drag and animation layers; the earlier hand-built `wgpu` surface proposal is superseded.

## Stage G — later

1. Tighten editor damage rectangles (S).
2. Diagnose the fullscreen fallback to Direct during warmup before enabling damage by default or combining it with fullscreen direct-to-display.
3. Remove the retained B → drawable copy with an IOSurface-backed layer (L). Together, the A → B blit and the final copy consumed 55–63% of shift-frame GPU time in G3b.
4. Revisit non-planner typing CPU only if the measured increase reappears.
5. Metal scroll shift is implemented and opt-in. It is not recommended until the B → drawable copy is removed.
6. Record 60 seconds of real trackpad deltas with the owner present to measure whole-device-pixel motion during gestures and momentum.
7. Explain the G-R2e damage-off scroll baseline of 1.713 ms/frame. The same-build G3b fullscreen controls did not reproduce it.

See the [Stage G close-out](perf/G-close.md#backlog) and the [G3b scroll measurements](perf/G3b-scroll-planner.md).

## Phase 5 Chorus integration (ongoing)

17. Turn gaps found while using RustUI in Chorus into tickets.

## Phase 6 Distribution (1.0)

19. see Stages J–N.
