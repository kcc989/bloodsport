"""Binary coverage masks and bounded edge diagnostics on decoded RGBA8 images."""
from functools import reduce

from PIL import Image, ImageChops, ImageFilter

CONTRAST = 32
EDGE_DENOMINATOR = 200


def binary(image, minimum):
    return image.point([0] * minimum + [255] * (256 - minimum))


def count(image):
    return image.histogram()[255]


def coverage(path, size):
    if not path:
        return Image.new("L", size, 255)
    with Image.open(path, formats=["PNG"]) as mask:
        if mask.size != size or mask.mode not in ("L", "1") or mask.n_frames != 1:
            raise ValueError("expected a same-size single grayscale mask PNG")
        mask = mask.convert("L")
        if not count(mask) or sum(mask.histogram()[1:255]):
            raise ValueError("mask must be binary and include at least one white pixel")
        return mask


def edges(image):
    # Require a high-contrast RGB neighborhood in BOTH images. A new edge
    # in the candidate cannot authorize its own tolerance.
    def contrast(channel):
        return ImageChops.subtract(channel.filter(ImageFilter.MaxFilter(3)),
                                   channel.filter(ImageFilter.MinFilter(3)))
    return binary(reduce(ImageChops.lighter, map(contrast, image.split()[:3])), CONTRAST)


def analyze(before, after, included, tolerance, edge, output):
    size = included.size
    a, b = (Image.frombytes("RGBA", size, data) for data in (before, after))
    channels = ImageChops.difference(a, b).split()
    delta = reduce(ImageChops.lighter, channels)
    active = ImageChops.darker(delta, included)
    exact = binary(active, 1)
    changed = binary(active, tolerance + 1)
    area = count(included)
    shared = ImageChops.darker(edges(a), edges(b)) if count(changed) else Image.new("L", size)
    boundary = ImageChops.darker(changed, shared)
    interior = ImageChops.subtract(changed, boundary)
    # Alpha never receives extra tolerance. Reject the entire allowance if
    # too many edge pixels need it, avoiding any order-dependent acceptance.
    eligible = ImageChops.subtract(boundary, binary(active, edge + 1))
    eligible = ImageChops.subtract(eligible, binary(channels[3], tolerance + 1))
    budget = area // EDGE_DENOMINATOR if edge > tolerance else 0
    accepted = eligible if count(eligible) <= budget else Image.new("L", size)
    failed = ImageChops.subtract(changed, accepted)
    outside = ImageChops.subtract(binary(delta, 1), included)
    bounds = failed.getbbox()
    first = failed.tobytes().find(b"\xff") if bounds else -1
    hist = active.histogram()
    result = dict(
        included_pixels=area, masked_changes=count(outside), exact_changes=count(exact),
        max_channel_delta=delta.getextrema()[1], included_peak=active.getextrema()[1],
        mean_max_delta=sum(i * n for i, n in enumerate(hist)) / area,
        edge_pixels=count(boundary), interior_pixels=count(interior),
        edge_budget=budget, accepted_edges=count(accepted), changed_pixels=count(failed),
        bounds=bounds, first_pixel=[first % size[0], first // size[0]] if bounds else None,
    )
    if output:
        heat = Image.new("RGB", size)
        for mask, color in ((outside, "#666666"), (exact, "#244d96"),
                            (interior, "#ff284f"), (boundary, "#ffae26"), (accepted, "#00ccba")):
            heat.paste(color, mask=mask)
        heat.save(output)
    return result
