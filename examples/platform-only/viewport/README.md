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
