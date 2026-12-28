"""Optional visible-pixel evidence for the final confirmation of a paired reduction."""

from adapters import canonical
import film
from session_export import sha, visible_pixels
import visual


def selected(kept, frames):
    # Only retain surviving source actions that the original plan explicitly selected.
    return [(tick, src) for tick, src in enumerate([0, 1, *(i+2 for i in kept)]) if src in frames]


def receipt(path):
    if path.is_symlink() or not path.is_file() or not 0 < path.stat().st_size <= 8 << 20:
        raise ValueError("missing or oversized reduction PNG")
    digest = sha(path.read_bytes())
    image = film.decode(path, digest)
    return dict(file=path.name, png_sha256=digest, rgba_sha256=sha(image.tobytes()), size=image.size)


def verify(folder, evidence, kept, plan):
    if (type(kept) is not list or not kept or any(type(i) is not int or not 0 <= i < plan["steps"] for i in kept)
            or kept != sorted(set(kept)) or type(evidence) is not dict):
        raise ValueError("invalid reduced capture selection")
    frames = evidence["frames"]
    if type(frames) is not list or len(frames) != len(selected(kept, plan["frames"])):
        raise ValueError("invalid reduced frame count")
    for item, (tick, src) in zip(frames, selected(kept, plan["frames"])):
        if type(item) is not dict or item["tick"] != tick or item["source_tick"] != src:
            raise ValueError("invalid reduced frame linkage")
        for role in ("baseline", "candidate", "diff"):
            expected = receipt(folder / f"{tick:02d}-{role}.png")
            if canonical(item[role]) != canonical(expected):
                raise ValueError("reduced PNG digest mismatch")


def capture(stage, recording, rows, source, kept, plan, edge):
    frames = []
    for tick, src in selected(kept, plan["frames"]):
        item = dict(tick=tick, source_tick=src)
        images = []
        for i, role in enumerate(("baseline", "candidate")):
            row = rows[i]
            raw = recording / str(i) / f"{tick:04d}.png"
            image = visible_pixels(film.decode(raw, row["captures"][tick]))
            images.append(image)
            dest = stage / f"{tick:02d}-{role}.png"
            image.save(dest)
            item[role] = receipt(dest)
            original = next(f for f in source[i]["frames"] if f["tick"] == src)
            item["source_" + role] = original
        a, b = images
        if a.size != b.size:
            raise ValueError("reduced frame dimensions differ")
        diff = stage / f"{tick:02d}-diff.png"
        metrics = visual.analyze(a.tobytes(), b.tobytes(), visual.coverage(None, a.size), 0, edge, diff)
        changed = sorted(k for k, v in rows[0]["timeline"][tick].items() if rows[1]["timeline"][tick][k] != v)
        kind = ("public_and_pixels" if metrics["exact_changes"] else "public_only") if changed else (
            "pixels_only" if metrics["exact_changes"] else "equal")
        item.update(diff=receipt(diff), metrics=metrics, public_changes=changed, kind=kind,
                    within_tolerance=metrics["changed_pixels"] == 0)
        frames.append(item)
    return dict(format="bloodsport.reduced-frames.1", frames=frames, edge_tolerance=edge,
                channel_tolerance=0, edge_contrast=visual.CONTRAST, edge_fraction=1/visual.EDGE_DENOMINATOR)
