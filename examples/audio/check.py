"""Verify the actual stereo PCM file, allowing one LSB of encoder dither."""
import struct
import sys
import wave

with wave.open(sys.argv[1], "rb") as wav:
    assert wav.getparams()[:4] == (2, 2, 48000, 9600)
    frames = list(struct.iter_unpack("<hh", wav.readframes(9600)))
    assert len(frames) == 9600
    assert max(range(len(frames)), key=lambda i: abs(frames[i][0])) == 3600
    left, right = frames[3600]
    assert 6500 < left < 8500 and abs(left + 2 * right) < 5
    assert all(abs(v) <= 1 for pair in frames[:2400] + frames[7200:] for v in pair)
    print("Verified stereo PCM16 at 48 kHz, peak frame 3600", left, right)
