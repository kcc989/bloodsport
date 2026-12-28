# Two-contact transforms

Run `examples/platform-only/pair/run.sh --web` and visit the printed
loopback address. Touch the square with two contacts and move them to
read centroid pan, scale and signed clockwise rotation from their initial
positions. The demo sticks to the first two distinct IDs. Lift all contacts
and choose **Reset recording** for a new selection or after 64 events.

The [Blood model](app/main.blood) depends only on input. A caller specifies
two IDs and an exact event prefix, including cuts between tied timestamps.
It rebuilds a four-slot tracker from BSIR, uses the first valid pair as the
baseline and drops that baseline whenever the pair is unavailable. Status
0 means waiting, 1 baseline, 2 delta and −1 invalid. Read the six signed
64-bit values only on 2. This bounded demo replays on each update. A live
application can keep the tracker and baseline between updates instead.

A resize advances the application coordinate revision. The browser checks
event-time logical extents before each touch because ResizeObserver may run
later. If the extent changed, it records Resize first at the same timestamp
and ignores the equivalent observer notification. The SDL example uses
FIFO resize delivery and normalizes touch positions against that extent.
After a change the app needs a fresh position from each selected contact.
A camera transform with unchanged extent would need its own recorded
revision boundary.

## Repeat the check

Run `examples/platform-only/pair/run.sh --installed-check` with Blood
0.0.25, SDL2 development headers, a C compiler, Python Playwright and
Chromium. Omit the flag for the working tree. The script installs and
audits a fresh host kit, builds a separate app workspace, sends synthetic
touch events through SDL's dummy driver and exercises Chromium's mobile
emulation at device scale 2. It checks an emulated tap and scripted touch
PointerEvents, including cancellation, stale movement, ID reuse and blur.
Native and WASM replay both recordings and compare 12 exact integer
snapshots. SDL sends up where Chromium sends cancel. The pair ends on
either event. Host clocks, event tags and physical device behavior are
outside that equality check.
