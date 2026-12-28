# SDL2 stereo queue

Install SDL2 development headers and libraries, Clang and Python 3. After
`scripts/bootstrap.sh`, run `examples/audio-sdl/run.sh` on Linux. BLOOD can
override the compiler with an absolute path. The script checks the isolated
packages, tests dummy devices and runs a release example against SDL's disk
driver. It verifies the captured stereo frames after the caller mutates its
input. No physical output is required.

Use a single application thread for all calls, including open and close.
The adapter owns one SDL playback device at a time and balances its own SDL
audio subsystem reference. Do not independently close that device or shut
down SDL while it is open. The host service is the raw ABI. Use the Device
methods for typed results. Device copies refer to the same generation and
become invalid on close.

Open returns None on failure or if already open. The device starts paused.
Submit interleaved stereo f32 at 48000 Hz, for example a region mixer's
`buffer.samples` after checking its rate and peak. The queue limit is 48000
frames. Empty, odd-length, oversize or out-of-range input (including NaN)
is rejected. SDL copies successful submissions. Resume starts consumption,
pause preserves queued data and close discards any remainder. Frames reports
queued frames or -1 for stale IDs. Zero does not guarantee the hardware has
finished playback. Feed data before underrun and recover from device changes
by closing and reopening. No automatic scheduling, selection or hotplug
notification. This adapter does not expose real-time callback code.
