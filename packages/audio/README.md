# Bloodsport audio regions

After `scripts/bootstrap.sh`, run `examples/audio/run.sh` with Python 3,
curl, shasum and Clang. Set BLOOD to an absolute compiler path to override
the bootstrap. Set BLOOD_SOURCE to an existing Blood checkout for offline
use. The runner verifies the three required Blood 0.0.25 source files,
compares the extracted mixer against vendored Bloodshot, checks and tests a
temporary workspace and runs a native release app. It verifies the resulting
PCM and saves it to `target/audio.wav`.

Add the adapter and Blood's audio package as dependencies as in
`examples/audio/package.blood`. The upstream package declares Fs for WAV
I/O. Mixing itself needs no host services. The example supplies a stereo
test impulse, retains its own source and destination and writes the result.

`bloodsport.audio.mix_region` adds a half-open source range (nanoseconds)
into a caller-owned interleaved stereo float buffer at an explicit offset
relative to that buffer. The gain is dB and fades are milliseconds. Source
and destination sample rates may differ. Use positive rates up to 768 kHz
and finite samples and controls. Empty ranges do nothing. Output truncates
at the destination length. Mixing does not limit peaks. Resampling can
allocate, so prepare buffers outside real-time callbacks.

Extraction keeps
the upstream functions intact and changes the namespace. To regenerate,
run `packages/audio/extract.sh > packages/audio/region.blood` from the root
and inspect the diff after any vendor change. The MIT notice covers both
sources. See vendor/bloodshot/THIRD-PARTY-NOTICES.md for upstream notices.

## Streaming and spatial buses

Run `examples/audio-sdl/run.sh` with SDL2 development files to exercise a
stream, two listener orientations, a stereo send and captured queue output.
See examples/audio-sdl/main.blood for the full application loop.

- Create one mono `stream(rate, capacity)` per source on the application thread.
  Capacity rounds up to a power of two, with a maximum of 1048576 samples.
  Push normalized float chunks, checking available space. A rejected chunk
  leaves all pending samples intact. No background reader or automatic clock.
- Use `gain_at(listener, emitter)` to calculate equal-power left/right gains
  from the listener's nonzero right axis. Positions use the same units as
  reference_distance. Level falls off with inverse distance outside the
  reference radius. Gain accepts -120 to +24 dB. Center pan is unity per
  channel. Hard pan can exceed unity, so allow mix headroom.
- Render into a same-rate stereo audio.Buffer bus at an explicit frame offset.
  The result reports frames consumed. On underrun the remaining mix is left
  untouched. Clear bus samples yourself before reusing the buffer. Multiple
  streams can accumulate into one bus. Use send to add the complete bus to a
  same-rate master with its own offset and dB gain. There is no limiter.
- Submit the master to an output adapter. SDL requires 48 kHz and finite
  samples within [-1, 1]. The package does not own voices, devices or a world.

The ring is Blood v0.0.25 pkg/audio/core/ring.blood with a namespace change.
Verify extraction with `packages/audio/extract-ring.sh | cmp - packages/audio/ring.blood`.
The extractor checks the upstream SHA-256 before emitting source.
