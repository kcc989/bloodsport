# One 320 × 180 view in two hosts

Run `./run.sh native` or `./run.sh web` here. For web open the printed loopback
address. Click the view and move the pointer. The yellow square follows the
pointer over green content and disappears over dark bars. The browser reports
the selected design cell. Move focus elsewhere to turn the view slate. Resize
the native window or narrow the browser. Escape closes the native example.

The script creates a temporary Blood 0.0.25 workspace with only platform, input
and the application model. The native executable links the model as a static
library via its generated C header and borrows a window from the SDK SDL bridge.
The browser loads the same export from WASM. Both renderers clip to the
returned framebuffer rectangle. Coordinates in output words 4–7 are valid only
for state 2. This single-marker app uses the latest absolute sample and clears
it on resize, blur, touch end or capture change. It does not accumulate relative
mouse deltas or associate multiple simultaneous contacts.

## Reproduce

- `./run.sh headless` checks and tests the isolated packages without a display.
- `CHROMIUM=/usr/bin/chromium ./run.sh check` adds a Linux SDL window under
  private Xvfb and a loopback Chromium test. Install SDL 2.26+ development
  files, a C compiler, Xvfb, xauth, xwininfo, libXtst, Python Pillow and
  Playwright. Omit CHROMIUM for Playwright's bundled browser.
- `./run.sh wayland` runs the native app inside Weston's X11 backend with
  Pixman and kiosk shell in private Xvfb. The SDL window surface needs a
  working presentation backend such as Mesa EGL. Weston 14 was exercised.

The X11 check samples pixels before and after focus loss, changes from
horizontal to vertical bars and verifies clipping. Weston checks the initial
800 × 600 kiosk fit, input and exit. Chromium checks a captured drag beyond
the canvas, CSS resize, focus loss, scale factors 1, 1.25 and 2, and an
emulated scale change with unchanged CSS dimensions. Display scaling is
synthetic. No physical screen, touch hardware or monitor transition is required.

## Selection rulers

Run `./run.sh regions` for two SDL windows or `./run.sh web` and open
`/regions.html` for two independent canvas/input pairs. Each slate ruler
starts with 16 occupied slots. Click to place a yellow caret. Drag in SDL or
Shift-click in the browser to extend a green selection in either direction.
Type a single ASCII letter to replace it. Switch to the other ruler to see
the first caret disappear. Escape exits the native sample.

The shared Blood model projects a fixed grid into framebuffer and logical
rectangles. The SDL app submits the logical caret to SDL, retains only slot
counts and accepts one printable ASCII byte per commit. Both apps use the
queued press coordinates and reject changed logical extents. The browser leaves text in visible,
application-owned fields, observes selection on the focused control and
moves focus into a field only on a trusted ruler press. Each slot corresponds
to one UTF-16 unit in this browser example. Use ASCII to compare the examples.
These rulers demonstrate geometry and ownership. Use real text shaping and
grapheme boundaries for general editing. No entered text is logged or sent
to the loopback server.

`./run.sh check` verifies backward selection, resize, replacement, and focus
handoff on X11 and Chromium. The browser run also checks pointer capture
release, letterbox rejection, live DPR changes and 125% CSS zoom. The SDL
dummy lifecycle test in `../check-native.sh` records submitted rectangles and
rejects invalid, unfocused and stale owners. Physical keyboard, IME candidate
placement and monitor changes were not tested. The Weston check covers only
the original single-window view.

## Delayed input proof

`./run.sh check` also compares 514 ordered pointer rows from SDL dummy and
Chromium. A stalled peer fills SDL's 512-slot window FIFO. The browser uses
a 512-entry ring and retries two full offers after draining a slot. Synthetic
mouse and touch events cross a 400 × 300 to 800 × 600 transition. Chromium
also changes CSS zoom during focus, restores it, then changes it again at
resize. The test drains the old and new samples after these layout changes.

The same Blood export maps each row into a later 800 × 600 viewport under
all three remap policies. The original press at (160,150) maps to design
column 64 when keeping its logical cell or 128 when scaling. Strict extent
matching rejects it. The fixture compares raw positions, event tags and
resolved columns in FIFO order. Its temporary rows omit timestamps and
never contain text. The separate [burst test](../BURSTS.md) exercises timed
BSIR replay, coalesced moves, relative capture and simulated controller axes.
