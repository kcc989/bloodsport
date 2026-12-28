"""A compressed fixture streams from FFmpeg into the Blood SDL queue."""
from pathlib import Path
from tempfile import TemporaryDirectory
import struct
import subprocess
import os

player = Path("target/pipe-player").resolve()
with TemporaryDirectory() as tmp:
    flac = Path(tmp, "input.flac")
    capture = Path(tmp, "result.raw")
    pcm = b"".join(struct.pack("<hh", i%12345 + 1, -(i%17213 + 1)) for i in range(48000))
    ffmpeg = ["ffmpeg", "-v", "error", "-xerror", "-nostdin"]
    subprocess.run(ffmpeg + ["-f", "s16le", "-ar", "48000", "-ac", "2", "-i", "pipe:0", flac],
                   input=pcm, check=True)
    env = dict(os.environ, SDL_AUDIODRIVER="disk", SDL_DISKAUDIOFILE=str(capture))
    with subprocess.Popen(ffmpeg + ["-i", flac, "-f", "s16le", "pipe:1"], stdout=subprocess.PIPE) as decoder:
        subprocess.run([player], stdin=decoder.stdout, env=env, check=True, timeout=8)
        assert decoder.wait(timeout=1) == 0
    frames = list(struct.iter_unpack("=ff", capture.read_bytes()))
    first = next(i for i,pair in enumerate(frames) if pair != (0,0))
    for i,(l,r) in enumerate(struct.iter_unpack("<hh", pcm)):
        assert frames[first+i] == (l/32768, r/32768), i
    assert all(f == (0,0) for f in frames[first+48000:])
    subprocess.run([player], env=dict(os.environ, SDL_AUDIODRIVER="dummy"),
                   input=pcm[:8], check=True, timeout=4)
    bad = subprocess.run([player], env=dict(os.environ, SDL_AUDIODRIVER="dummy"),
                         input=pcm[:7], capture_output=True, timeout=4)
    assert bad.returncode and b"std.sys.IoError" in bad.stderr, bad.stderr
    print("48000 contiguous stereo frames and truncated input verified")
