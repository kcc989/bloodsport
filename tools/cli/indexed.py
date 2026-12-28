"""Write an application-supplied indexed framebuffer from one named trace stream."""
import re


def capture(folder, trace, config):
    from PIL import Image

    if len(trace["ticks"]) > 64:
        raise ValueError("indexed evidence is bounded to 64 input actions")
    stream, size = config["stream"], config["size"]
    scale, colors = config["scale"], config["palette"]
    if (not isinstance(stream, str) or type(size) is not list or len(size) != 2
            or any(type(n) is not int or not 1 <= n <= 1024 for n in size)
            or type(scale) is not int or not 1 <= scale <= 16
            or size[0]*size[1]*scale*scale > 4194304
            or type(colors) is not list or not 1 <= len(colors) <= 256
            or any(type(color) is not str or not re.fullmatch("[0-9a-fA-F]{6}", color) for color in colors)):
        raise ValueError("invalid indexed_frame size, scale or RGB palette")
    palette = bytes.fromhex("".join(colors))
    for i, tick in enumerate(trace["ticks"]):
        rows = [o["value"] for o in tick["streams"] if o["stream"] == stream]
        if (len(rows) != 1 or type(rows[0]) is not list or len(rows[0]) != size[0]*size[1]
                or any(type(v) is not int or not 0 <= v < len(colors) for v in rows[0])):
            raise ValueError(f"{stream} at input {i} requires {size[0]*size[1]} valid palette indices")
        image = Image.frombytes("P", tuple(size), bytes(rows[0]))
        image.putpalette(palette)
        output = image.convert("RGB").resize(tuple(n*scale for n in size), Image.Resampling.NEAREST)
        with (folder / f"{i:04d}.png").open("xb") as file:
            output.save(file, format="PNG")
    return stream
