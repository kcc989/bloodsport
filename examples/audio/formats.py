"""Exercise the CLI through native Blood using locally generated impulses."""
import ctypes as c
import os
from pathlib import Path
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
import wave

root = Path(__file__).resolve().parents[2]
(root / "target").mkdir(exist_ok=True)
library = root / "target/clips.so"
subprocess.run([os.environ.get("BLOOD", root / ".tools/blood/blood"), "build",
                "audio_demo", "--release", "--emit", "cdylib", "-o", library],
               cwd=root, check=True)
decode = c.CDLL(str(library)).bs_import_pcm
decode.argtypes = [c.c_char_p, c.c_size_t, c.POINTER(c.c_float), c.c_size_t]
decode.restype = c.c_uint64
out = (c.c_float * 48000)()
tool = root / "packages/audio/prepare.py"
with TemporaryDirectory() as directory:
    scratch = Path(directory)
    source = scratch / "input.wav"
    with wave.open(str(source), "wb") as wav:
        wav.setparams((2, 2, 48000, 0, "NONE", "not compressed"))
        wav.writeframes(bytes(4096*4) + struct.pack("<hh", 16384, -8192)*16 + bytes(7888*4))
    for ext, codec in [("flac", "flac"), ("ogg", "libvorbis"), ("opus", "libopus"), ("mp3", "libmp3lame")]:
        packed = scratch / ("input." + ext)
        prepared = scratch / (ext + ".wav")
        subprocess.run(["ffmpeg", "-v", "error", "-i", source, "-c:a", codec, packed], check=True)
        subprocess.run([sys.executable, tool, packed, prepared], check=True)
        data = prepared.read_bytes()
        assert not decode(data, len(data)-1, out, len(out))
        assert not decode(data, len(data), out, 1)
        t = time.perf_counter_ns()
        n = decode(data, len(data), out, len(out))
        ns = time.perf_counter_ns()-t
        assert 11900 <= n <= 13200
        expected = struct.iter_unpack("<h", data[44:])
        assert all(out[i] == value / 32768 for i, (value,) in enumerate(expected))
        peak = max(range(n), key=lambda i: abs(out[2*i]))
        print(ext, peak, out[2*peak:2*peak+2])
        assert abs(peak-4096) <= 1152 and out[2*peak] > 0.1 and out[2*peak+1] < -0.04
        if ext == "flac":
            assert n == 12000 and peak == 4096 and out[8192:8194] == [0.5, -0.25]
        print(ext, n, "frames,", ns, "ns Blood decode + copy")

    # A rejected conversion must not truncate an existing artifact.
    rejected = subprocess.run([sys.executable, tool, source, source], capture_output=True)
    assert rejected.returncode and source.stat().st_size == 48044
    long_input = scratch / "over.wav"
    with wave.open(str(long_input), "wb") as wav:
        wav.setparams((1, 2, 8000, 0, "NONE", "not compressed"))
        wav.writeframes(bytes(41 * 8000 * 2))
    dest = scratch / "not-created.wav"
    rejected = subprocess.run([sys.executable, tool, long_input, dest], capture_output=True)
    assert rejected.returncode and not dest.exists()
