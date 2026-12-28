"""Optional visible-pixel evidence for the final confirmation of a paired reduction."""

from io import BytesIO

from PIL import Image, ImageOps

from adapters import canonical
from parity import sha as digest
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


def visual_policy(args, source):
    if not 0 <= args.channel_tolerance <= 8 or (
            args.edge_tolerance and args.edge_tolerance <= args.channel_tolerance):
        raise ValueError("visual-only runs require 0..8 channel tolerance below any edge allowance")
    if source[0]["result_sha256"] != source[1]["result_sha256"]:
        raise ValueError("visual-only diagnosis requires matching observation hashes")
    sizes = {tuple(f["size"]) for row in source for f in row["frames"]}
    if len(sizes) != 1:
        raise ValueError("visual-only diagnosis requires one capture size")
    mask = None
    if args.mask:
        if args.mask.is_symlink() or not args.mask.is_file() or not 0 < args.mask.stat().st_size <= 8 << 20:
            raise ValueError("expected a bounded local comparison mask")
        mask = args.mask.read_bytes()
    included = visual.coverage(BytesIO(mask) if mask else None, sizes.pop())
    return included, dict(channel_tolerance=args.channel_tolerance, edge_tolerance=args.edge_tolerance,
                          mask_sha256=sha(mask) if mask else None, coverage_sha256=sha(included.tobytes()))


def renderer_pin(rows):
    pins = []
    for row in rows:
        identity = row["renderer"]
        if (type(identity) is not dict or not {"api", "runtime", "adapter"} <= identity.keys()
                or any(type(v) is not str or not 1 <= len(v.strip()) <= 512 or v.strip().lower() == "unknown"
                       for v in identity.values())):
            raise ValueError("visual-only requires declared API, runtime and observed renderer adapter")
        pins.append(digest(identity))
    if pins[0] != pins[1]:
        raise ValueError("different renderer identities in paired captures")
    return pins[0]


def diagnosis(frames, actions):
    def first(key):
        for frame in frames:
            metrics = frame["metrics"]
            if metrics[key]:
                tick = frame["tick"]
                sample = dict(tick=tick, action=actions[tick], pixels=metrics[key])
                if key == "changed_pixels":
                    sample["first_pixel"] = metrics["first_pixel"]
                return sample
        return None
    exact, failure = first("exact_changes"), first("changed_pixels")
    status = ("different" if failure else "within_tolerance" if exact else
              "masked_only" if any(f["metrics"]["masked_changes"] for f in frames) else "equal")
    return dict(status=status, first_exact=exact, first_outside_policy=failure)


def pixel_signature(frames, actions, renderer, policy):
    """Bind the original action occurrence and the exact included pixels on both sides."""
    for frame in frames:
        if not frame["within_tolerance"]:
            return dict(source_tick=frame["source_tick"], action=actions[frame["tick"]],
                        renderer_sha256=renderer, policy_sha256=digest(policy),
                        size=frame["baseline"]["size"], changed_pixels=frame["metrics"]["changed_pixels"],
                        baseline_rgba_sha256=frame["baseline"]["rgba_sha256"],
                        candidate_rgba_sha256=frame["candidate"]["rgba_sha256"],
                        diff_rgba_sha256=frame["diff"]["rgba_sha256"])
    return None


def retained_observations(rows, source, indices):
    ticks = [0, 1, *(i+2 for i in indices)]
    return (rows[0]["result_sha256"] == rows[1]["result_sha256"]
            and all(canonical(row["timeline"]) == canonical([original["timeline"][i] for i in ticks])
                    for row, original in zip(rows, source, strict=True)))


def capture(stage, recording, rows, source, kept, plan, edge, policy=None, *, full=True):
    frames = []
    tolerance = policy[1]["channel_tolerance"] if policy else 0
    for tick, src in selected(kept, plan["frames"]):
        item = dict(tick=tick, source_tick=src)
        images = []
        for i, role in enumerate(("baseline", "candidate")):
            row = rows[i]
            raw = recording / str(i) / f"{tick:04d}.png"
            image = visible_pixels(film.decode(raw, row["captures"][tick]))
            original = next(f for f in source[i]["frames"] if f["tick"] == src)
            if policy and (list(image.size) != original["size"] or
                           full and sha(image.tobytes()) != original["rgba_sha256"]):
                raise ValueError("fresh visual capture differs from recorded pixels")
            images.append(image)
            dest = stage / f"{tick:02d}-{role}.png"
            if policy and policy[1]["mask_sha256"]:
                masked = Image.new("RGBA", image.size)
                masked.paste(image, mask=policy[0])
                masked.save(dest)
            else:
                image.save(dest)
            item[role] = receipt(dest)
            item["source_" + role] = original
        a, b = images
        if a.size != b.size:
            raise ValueError("reduced frame dimensions differ")
        diff = stage / f"{tick:02d}-diff.png"
        included = policy[0] if policy else visual.coverage(None, a.size)
        metrics = visual.analyze(a.tobytes(), b.tobytes(), included, tolerance, edge, diff)
        if policy and policy[1]["mask_sha256"]:
            with Image.open(diff) as heat:
                clean = heat.convert("RGB")
            clean.paste("black", mask=ImageOps.invert(included))
            clean.save(diff)
        changed = sorted(k for k, v in rows[0]["timeline"][tick].items() if rows[1]["timeline"][tick][k] != v)
        kind = ("public_and_pixels" if metrics["exact_changes"] else "public_only") if changed else (
            "pixels_only" if metrics["exact_changes"] else "equal")
        item.update(diff=receipt(diff), metrics=metrics, public_changes=changed, kind=kind,
                    within_tolerance=metrics["changed_pixels"] == 0)
        frames.append(item)
    return dict(format="bloodsport.reduced-frames.1", frames=frames, edge_tolerance=edge,
                channel_tolerance=tolerance, edge_contrast=visual.CONTRAST, edge_fraction=1/visual.EDGE_DENOMINATOR)
