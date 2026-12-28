"""Optional offline PNG/JPEG adapter for Bloodshot BMAS v1. No network I/O."""
import argparse
import hashlib
import io
import json
from pathlib import Path
import struct

from PIL import Image, features

MAX_SOURCE = 32 << 20


def _digest(data):
    return hashlib.sha256(data).hexdigest()


def _key(decoder, source_hash):
    # Bloodshot CacheKey.new(...,1).tag(decoder).tag(source_hash).hex()
    name = b"bloodsport.rgba8"
    fields = b"bmas-k" + struct.pack("<HIQ", 1, 1, len(name)) + name
    for value in (decoder.encode(), source_hash.encode()):
        fields += struct.pack("<BQ", 1, len(value)) + value
    return _digest(fields)


def _inspect(source):
    if not 0 < len(source) <= MAX_SOURCE:
        raise ValueError("Invalid encoded image size")
    with Image.open(io.BytesIO(source), formats=("PNG", "JPEG")) as image:
        width, height = image.size
        if max(width, height) > 8192 or width * height > 16_777_216:
            raise ValueError("Image exceeds texture budget")
        if getattr(image, "n_frames", 1) != 1:
            raise ValueError("Expected one still image")
        if image.mode not in ("1", "L", "LA", "P", "RGB", "RGBA"):
            raise ValueError("Unsupported image mode")
        codec = image.format
        if codec == "PNG" and source[24] > 8:
            raise ValueError("Expected at most eight bits per channel")
        image.verify()
    decoder = f"Pillow/{Image.__version__} {codec} " + " ".join(
        f"{k}/{features.version(k)}" for k in ("jpg", "libjpeg_turbo", "zlib", "zlib_ng"))
    return codec, width, height, decoder


def _header(width, height, rgba):
    return struct.pack("<4sHHIIIIQ32s", b"BMAS", 1, 3, width, height, 0, 1,
                       len(rgba), hashlib.sha256(rgba).digest())


def _manifest(source, artifact, width, height, decoder):
    source_hash = _digest(source)
    manifest = dict(schema=1, width=width, height=height, decoder=decoder,
                    source_sha256=source_hash, dependency_sha256=_key(decoder, source_hash),
                    artifact_sha256=_digest(artifact))
    return (json.dumps(manifest, sort_keys=True, separators=(",", ":"))+"\n").encode()


def cook(source: bytes) -> tuple[bytes, bytes]:
    """Return BMAS RGBA8 and a UTF-8 JSON manifest for caller-provided bytes."""
    return _cook(source, None)


def _reuse(previous, source, width, height, decoder):
    prior, metadata = previous
    length = 64 + width * height * 4
    if not metadata.is_file() or not prior.is_file() or prior.stat().st_size != length:
        return None
    with metadata.open("rb") as stream:
        cached = stream.read(4097)
    # Reject stale dependencies before reading up to 64 MiB of RGBA data.
    if len(cached) > 4096 or _key(decoder, _digest(source)).encode() not in cached:
        return None
    with prior.open("rb") as stream:
        artifact = stream.read(length+1)
    # The prefilter above never authorizes reuse. Require the exact canonical
    # manifest and reconstruct the BMAS header, including the pixel digest.
    if (len(artifact) == length and cached == _manifest(source, artifact, width, height, decoder)
            and artifact[:64] == _header(width, height, memoryview(artifact)[64:])):
        return artifact, cached
    return None


def _cook(source, previous):
    codec, width, height, decoder = _inspect(source)
    if previous:
        hit = _reuse(previous, source, width, height, decoder)
        if hit:
            print("reused verified texture")
            return hit
    with Image.open(io.BytesIO(source), formats=(codec,)) as image:
        rgba = image.convert("RGBA").tobytes()
    artifact = _header(width, height, rgba) + rgba
    return artifact, _manifest(source, artifact, width, height, decoder)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("source", type=Path)
    parser.add_argument("destination", type=Path, help="new output directory")
    parser.add_argument("--reuse", type=Path, help="trusted previous texture or skin output")
    args = parser.parse_args()
    previous = None
    if args.reuse:
        metadata = args.reuse / "texture-manifest.json"
        if not metadata.exists():
            metadata = args.reuse / "manifest.json"
        previous = args.reuse / "texture.bmas", metadata
    with args.source.open("rb") as stream:
        artifact, manifest = _cook(stream.read(MAX_SOURCE+1), previous)
    args.destination.mkdir()
    (args.destination / "texture.bmas").write_bytes(artifact)
    (args.destination / "manifest.json").write_bytes(manifest)


if __name__ == "__main__":
    main()
