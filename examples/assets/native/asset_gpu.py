"""Calls gpu.so in the current folder. An array or bytes goes as a pointer with a length, and an integer as 32 bits."""
import ctypes as c
import os
from pathlib import Path

import numpy as np

library = c.CDLL("./gpu.so")
library.asset_open.restype = c.c_uint64
LENIENT = int(os.environ.get("BS_ALLOW_NONCOMPLIANT", "").lower() in ("1", "true"))


def call(name, *args):
    values = []
    for a in args:
        if a is None:
            values += [None, c.c_size_t(0)]
        elif isinstance(a, (c.c_void_p, c.c_size_t)):
            values.append(a)
        elif isinstance(a, bytes):
            values += [a, c.c_size_t(len(a))]
        elif isinstance(a, np.ndarray):
            values += [c.c_void_p(a.ctypes.data), c.c_size_t(a.size)]
        else:
            values.append(a if isinstance(a, c.c_uint64) else c.c_uint32(a))
    return getattr(library, name)(*values)


def check(name, *args):
    """Calls a function that ends with a place for its error text."""
    why = np.zeros(200, np.uint8)
    size = call(name, *args, why)
    if size:
        raise RuntimeError(f"{name}: {why[:size].tobytes().decode()}")


def raw(array):
    """The bytes of an array, in place."""
    return None if array is None else array.reshape(-1).view(np.uint8)


def draw_mask(bind, frames, packet, color, out, spots=None, sequence=None):
    """Draws the alpha test, and its moving spot light if there are packets for it."""
    check("asset_draw_mask", LENIENT, shader(), raw(bind), frames, packet, raw(color), len(color), raw(out), raw(spots), raw(sequence))


def draw_surface(bind, frames, packet, shadow_size, color, out, normal=None, orm=None, glow=None):
    """Draws a mesh with RGBA8 maps. The packet must have its exact length."""
    maps = []
    for image in (color, normal, orm, glow):
        maps += [None, 0, 0] if image is None else [raw(image), image.shape[1], image.shape[0]]
    check("asset_draw_surface", LENIENT, shader(), raw(bind), frames, packet, shadow_size, *maps, raw(out))


def draw_mesh(poses, indices, camera, tint, color, size=(384, 384)):
    """Gives an image for each pose. The vertices have eight floats."""
    out = np.empty((len(poses), size[1], size[0], 4), np.uint8)
    check("asset_draw_mesh", LENIENT, *size, shader("mesh"), b"".join(p.tobytes() for p in poses), len(poses),
          np.ascontiguousarray(indices, np.uint32).reshape(-1), np.array(camera, np.float32), np.array(tint, np.float32),
          raw(color), color.shape[1], color.shape[0], raw(out))
    return out


def morph_skin(packet, bind, joints, weights, offsets, vertices):
    """Gives the computed vertex buffer: four floats for each vertex, and then eight."""
    out = np.empty(12*vertices, np.float32)
    joints, weights, offsets = [np.frombuffer(a, np.float32) for a in (joints, weights, offsets)]
    check("asset_morph_skin", LENIENT, shader(), bytes(packet), bytes(bind), joints, weights, offsets, vertices, raw(out))
    return out


def shader(name="lit"):
    return Path(f"web/{name}.wgsl").read_bytes()


class Device:
    """Runs command plans. The rows of `ops` are 32 bytes each."""

    def __init__(self, compressed=False):
        self.key = c.c_uint64(call("asset_open", LENIENT, int(compressed)))
        assert self.key.value, "no device"

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        assert call("asset_close", self.key) == 1

    def has_compression(self):
        return call("asset_has_compression", self.key) == 1

    def run(self, ops, data, shaders, color=0, pixels=None, buffer=0, taps=None, keep=False):
        """Reads the texture `color` into `pixels` and the buffer `buffer` into `taps`. `keep` holds the result for `again`."""
        ends = np.cumsum([len(s) for s in shaders], dtype=np.uint32)
        count = len(ops)
        check("asset_run", self.key, c.c_void_p(ops.ctypes.data), c.c_size_t(count), bytes(data), b"".join(shaders), ends,
              color, raw(pixels), buffer, raw(taps), int(keep))

    def again(self, color, pixels):
        """Reads a texture of the last run that was kept."""
        check("asset_again", self.key, color, raw(pixels))
