# SDL2 stereo queue

Install SDL2 development headers and libraries, Clang and Python 3. After
`scripts/bootstrap.sh`, run `examples/audio-sdl/run.sh` on Linux, or on macOS
with the Homebrew sdl2 package. BLOOD can
override the compiler with an absolute path. The script checks the isolated
packages, tests dummy devices and runs a release example against SDL's disk
driver. It verifies the captured stereo frames after the caller mutates its
input. No physical output is required.

Run `examples/audio-sdl/run.sh --installed` to pack the current commit,
install and audit the `platform_native`, `audio_sdl` and `bloodsport.audio`
roots in a temporary directory, then run a dummy window and timer test and the
same stereo disk capture. Only the application is copied separately.
The private SDL event injection test runs in the checkout mode.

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
by closing and reopening. No automatic scheduling, selection or device
replacement. This adapter does not expose real-time callback code.

## Device changes

Poll `device.state()` for Paused, Playing, Lost or Closed. On Lost,
submissions report Lost. Close the handle and decide when to reopen the
default output. A successful clear removes queued samples without changing
pause state. Samples already in the hardware pipeline may still play.

`device.outputs_changed()` consumes a coalesced flag for playback-device
additions or removals since the previous call. A closed or stale handle yields
None. SDL event watches can run on other threads. The callback updates only
atomic flags and never calls Blood, retains application pointers or removes
events from the queue. The application still owns event pumping and filters.
Disabled or filtered SDL events may prevent topology notifications, so check
state as well. Closing unregisters the watch before releasing the device.

The native fixture also compiles examples/audio-sdl/events.c with a C11
compiler. It injects SDL events, including removal on a worker thread, checks
that the event remains queued and verifies detachment, loss and reopening.
This tests the SDL event path without physically disconnecting a device.

Use `device.refill(target, block)` on the application thread to ask how many
whole blocks can be submitted up to a chosen queue depth. Both arguments use
stereo frames. Ready(0) means wait for drain. Invalid, Lost and Closed are
distinct. This is an advisory snapshot. Always handle submission failure,
including removal between the query and submit. SDL queued frames exclude
hardware buffers and cannot establish audible playback.

The disk proof primes four blocks, resumes and feeds another 28 as space
appears. One run drained 16,384 frames in 326 ms on the virtual driver.
The capture checks exact 512-frame spacing, side and amplitude of every pulse.

### Pipe playback

`examples/audio-sdl/pipe.sh` builds target/pipe-player and requires a local
FFmpeg executable. A FLAC decoder runs separately from Blood's producer.
The player reads at most 2,047 bytes per call from stdin, carries incomplete
frames, primes 4,096 frames and polls a 4,608-frame target. The blocking
reader belongs on an application producer thread. Stream stalls may cause
underruns. No callback performs decoding or pipe I/O.

To play a local asset through the selected SDL device after building, run

```sh
ffmpeg -v error -nostdin -i input.flac -map 0:a:0 -ar 48000 -ac 2 -f s16le pipe:1 | target/pipe-player
```

With FFmpeg 7.1.5 and SDL disk, 48,000 contiguous frames drained in 1,097 ms
in one run. Every captured channel matched the original fixture. A separate
SDL dummy check verifies a short valid stream and failure on truncated EOF.
Physical device latency and audible playback were not measured.

### Explicit reset

Use Device.reset for a seek or before switching producers. It pauses the
current device before measuring and clearing its software queue. The
Discarded count is in stereo frames. Lost and Closed are distinct results.
The caller primes and resumes the same device or closes it explicitly.
Already submitted hardware buffers cannot be recalled. Device.clear
remains available when a pause is undesirable. The dummy driver test
fills all 48,000 frames, resets twice, reuses the device and rejects a
retired generation.
