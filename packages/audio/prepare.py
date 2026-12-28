"""Optional offline FFmpeg conversion for short, trusted local audio assets."""
import argparse
import subprocess
import wave
from pathlib import Path

DEMUX = {".ogg": "ogg", ".opus": "ogg", ".mp3": "mp3", ".flac": "flac", ".wav": "wav"}
RATE = 48000
LIMIT = 40 * RATE * 4


def prepare(source: Path, dest: Path):
    kind = DEMUX.get(source.suffix.lower())
    if not kind or not source.is_file() or source.stat().st_size > 32 * 1024**2:
        raise ValueError("Expected a supported local file of at most 32 MiB")
    # Feed an already opened regular file. Force a single demuxer and disable
    # external resources. One extra second detects overlong input.
    with source.open("rb") as data:
        pcm = subprocess.run([
            "ffmpeg", "-v", "error", "-xerror", "-nostdin", "-protocol_whitelist", "pipe",
            "-f", kind, "-i", "pipe:0", "-map", "0:a:0", "-t", "41",
            "-ar", str(RATE), "-ac", "2", "-f", "s16le", "pipe:1",
        ], stdin=data, stdout=subprocess.PIPE, check=True, timeout=30).stdout
    if not pcm or len(pcm) > LIMIT or len(pcm) % 4:
        raise ValueError("Expected 1 frame to 40 seconds of stereo output")
    with dest.open("xb") as file, wave.open(file, "wb") as wav:
        wav.setparams((2, 2, RATE, 0, "NONE", "not compressed"))
        wav.writeframes(pcm)
    return len(pcm) // 4


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("dest", type=Path)
    args = parser.parse_args()
    print(prepare(args.source, args.dest), "frames")
