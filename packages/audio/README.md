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

This package supports offline mixing and file output. No device, automatic
playback, voice pool, live streaming or latency guarantee. Extraction keeps
the upstream functions intact and changes the namespace. To regenerate,
run `packages/audio/extract.sh > packages/audio/region.blood` from the root
and inspect the diff after any vendor change. The MIT notice covers both
sources. See vendor/bloodshot/THIRD-PARTY-NOTICES.md for upstream notices.
