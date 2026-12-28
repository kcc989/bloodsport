"""Local Linux adapter for the generated triangle host ABI. Run as a subprocess."""
import ctypes as c
import json
import math
import sys

U32, Size, F32 = c.c_uint32, c.c_size_t, c.c_float
Ids = U32 * 2
Triangle = F32 * 16


def exact_number(value):
    # Playwright serializes integer-valued JavaScript numbers without a decimal point.
    if not math.isfinite(value):
        raise ValueError("non-finite host observation")
    return int(value) if value == int(value) else value


def restore(scene, ids):
    new = Ids()
    if scene.launch_resume(ids, 2, new, 2) != 1:
        raise ValueError("cannot restore checkpoint")
    if scene.launch_close(ids, 2) != 1:
        raise ValueError("cannot close previous world")
    return new


def sample(request):
    scene = c.CDLL(request["library"])
    launch = request["abi"] == "launch.v1"
    ids, record = Ids(), Triangle()
    if launch:
        scene.launch_open.argtypes = scene.launch_close.argtypes = [Ids, Size]
        scene.launch_height.argtypes = [Ids, Size]
        scene.launch_height.restype = F32
        scene.launch_resume.argtypes = [Ids, Size, Ids, Size]
        scene.launch_frame.argtypes = [Ids, Size, Triangle, Size, U32, U32, U32, U32]
        scene.launch_key.argtypes = [U32, c.c_int32, c.c_int32, c.c_uint64]
        if scene.launch_version() != 65536 or scene.launch_open(ids, 2) != 1:
            raise ValueError("failed to initialize launch ABI")
    elif request["abi"] == "pointer.v1":
        scene.draw_frame.argtypes = [Triangle, Size, U32, U32, F32, F32]
    else:
        raise ValueError("unsupported ABI")
    held = generation = tick = 0
    scale = 1
    pointer = [320, 200]
    rows, checkpoints = [], []
    saved = request.get("saved")
    if saved:
        if launch or saved["snapshot"] != "pointer.1" or saved["frames"] != request["restore_at"]:
            raise ValueError("invalid native pointer checkpoint")
        pointer, generation, scale = saved["pointer"], saved["generation"], saved["scale"]
        tick = saved["frames"]
    try:
        for i, (cmd, surface) in enumerate(zip(request["commands"], request["surfaces"], strict=True)):
            w, h = surface
            if saved and i < request["restore_at"]:
                continue
            if launch and i == request.get("restore_at"):
                ids = restore(scene, ids)
            if "input" in cmd:
                raise ValueError("use a custom adapter for custom commands")
            if "move" in cmd:
                pointer = cmd["move"]
            if cmd.get("click"):
                pointer = [320, 200]
            if "content" in cmd:
                data = cmd["content"]
                schema = "launch.1.rapier.00160001" if launch else "pointer.1"
                scale = data["fields"]["scale"]
                if (data["schema"] != "triangle.content.1" or data["snapshot"] != schema
                        or set(data["fields"]) != {"scale"} or type(scale) not in (int, float)
                        or not .25 <= scale <= 1.25):
                    raise ValueError("invalid registered content")
                if launch:
                    ids = restore(scene, ids)
                generation += 1
            if launch:
                jump = int(cmd.get("click", False))
                if cmd.get("key"):
                    for kind in (1, 2):
                        bits = scene.launch_key(held, kind, 44, tick * 1000000000 // 60)
                        held = bits & 1
                        jump |= bits >> 1
                if scene.launch_frame(ids, 2, record, 1, w, h, cmd["steps"], jump) != 1:
                    raise ValueError("launch frame failed")
                expected_x = w / 2
                expected_y = h * .9 - scene.launch_height(ids, 2) * min(w, h) * .28
                tick += cmd["steps"]
            else:
                expected_x, expected_y = pointer
                if scene.draw_frame(record, 1, w, h, expected_x, expected_y) != 1:
                    raise ValueError("draw frame failed")
                tick += 1
            x, y = record[0], (record[1] + record[3]) / 2
            radius = y - F32(y + (record[1] - y) * scale).value
            if request.get("capture") and i == request.get("capture_at", len(request["commands"])-1):
                for offset in range(0, 6, 2):
                    record[offset] = x + (record[offset] - x) * scale
                    record[offset+1] = y + (record[offset+1] - y) * scale
                with open(request["capture"], "xb") as output:
                    output.write(bytes(record))
            error = max(abs(x - expected_x), abs(y - expected_y))
            row = dict(frame=i+1, tick=tick, width=w, height=h, x=x, y=y, radius=radius,
                       error=error, generation=generation, scale=scale)
            if request.get("save_pointer"):
                checkpoints.append(dict(snapshot="pointer.1", frames=i+1, generation=generation, scale=scale,
                                        pointer=pointer))
            rows.append({k: exact_number(v) for k, v in row.items()})
    finally:
        if launch and scene.launch_close(ids, 2) != 1:
            raise ValueError("cannot close world")
    return dict(rows=rows, checkpoints=checkpoints) if request.get("save_pointer") else rows


if __name__ == "__main__":
    print(json.dumps(sample(json.load(sys.stdin)), allow_nan=False))
