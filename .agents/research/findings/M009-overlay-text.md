---
id: M009-overlay-text
date: 2026-12-31
mandate: M009
status: complete
---

# M009 · Overlay text display feasibility

## Implemented prototype

- Added a compact 3x5 ASCII text font and premultiplied-alpha text drawing
  in `overlay/text.{c,h}`. Text is shown in the bottom overlay strip on a
  translucent dark pill; long text keeps the most recent suffix.
- Extended the overlay stdin stream protocol backwards-compatibly:
  - `0..254` = raw audio level;
  - `FF FF` = level 255/1.0;
  - `FF 01 len_lo len_hi <UTF-8>` = replace the partial text.
  `overlay/wayland.c` parses frames across reads and draws text only while
  recording (`stop < 0`). `native/desktop.blood::meter` now escapes level 255.
- Added `--text TEXT` with `--demo` / `--frames` for manual and automated
  rendering checks. `overlay/test_text.c` verifies the protocol parser,
  escaping, level 1.0, and text drawing; `just test-dust` passes.

## Producer feasibility

The overlay can now display partial text. The missing piece is a live partial
text producer:

- Warm workers currently run only acoustic stage0 while recording; stage1
  decoding happens after release. There is no partial transcript event yet.
- Running a partial-only stage1 in parallel would add another large NPU graph
  resident alongside the existing workers. Current G002 peak budgets are tight
  (139.64 MB short vs 150 MB limit, 176.5 MB long vs 200 MB limit), so this
  likely violates the short-headroom budget unless a different partition or
  architecture is prototyped and measured.
- A CPU partial worker (the page's optional TinyASR-style path) would need new
  model/runtime packaging plus a P003/P004 resource exception and license
  review; it is outside current approved scope.
- A final-transcript display is low-risk (driver sends final text to overlay
  for the fade) but is not live partial text and does not improve perceived
  first-text latency.

## Decision information

Rendering and transport are ready. For true live partials, choose either an
approved optional CPU partial worker or a larger NPU partition/architecture
experiment with measured PSS/latency; without one, only final-text display or
dormant partial protocol is possible.
