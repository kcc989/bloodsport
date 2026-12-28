"""Local Linux adapter for the generated triangle host ABI. Run as a subprocess."""
import base64
import ctypes as c
import json
import math
import sys
from time import perf_counter_ns

CHANNELS = ("x", "y", "z", "vx", "vy", "vz", "qx", "qy", "qz", "qw", "mass", "wx", "wy", "wz")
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


def sample(request, emit=None):
    scene = c.CDLL(request["library"])
    markers = request.get("markers", 0)
    if markers:
        if not 2 <= markers <= 16:
            raise ValueError("invalid marker count")
        # Missing reader yields an empty stream, rejected by the paired audit.
        read = getattr(scene, "bs_profile_read", None)
        if read is None:
            markers = 0
    if markers:
        read.argtypes, read.restype = [U32], c.c_uint64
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
    checkpoint = None
    saved = request.get("saved")
    if launch and saved:
        data = base64.b64decode(saved["data"], validate=True)
        scene.launch_load.argtypes = [Ids, Size, c.c_char_p, Size]
        if scene.launch_load(ids, 2, data, len(data)) != 1:
            raise ValueError("solver rejected saved world")
        tick, held = saved["tick"], saved["held"]
        generation, scale = saved["generation"], saved["scale"]
    elif saved:
        if saved["snapshot"] != "pointer.1" or saved["frames"] != request["restore_at"]:
            raise ValueError("invalid native pointer checkpoint")
        pointer, generation, scale = saved["pointer"], saved["generation"], saved["scale"]
        tick = saved["frames"]

    def save(i):
        buffer = c.create_string_buffer(1048576)
        scene.launch_save.argtypes = [Ids, Size, c.c_void_p, Size]
        length = scene.launch_save(ids, 2, buffer, len(buffer))
        if not 0 < length <= len(buffer):
            raise ValueError("solver rejected save")
        return dict(snapshot="launch.1.rapier.00160001", frames=i, generation=generation,
                    scale=scale, tick=tick, held=held,
                    data=base64.b64encode(buffer.raw[:length]).decode())

    try:
        for i, (cmd, surface) in enumerate(zip(request["commands"], request["surfaces"], strict=True)):
            w, h = surface
            if saved and i < request["restore_at"]:
                continue
            if launch and i == request.get("save_at"):
                checkpoint = save(i)
            if launch and not saved and i == request.get("restore_at"):
                ids = restore(scene, ids)
            if request.get("profile"):
                start = perf_counter_ns()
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
            if request.get("profile"):
                if markers:
                    read(17)
                dispatched = perf_counter_ns()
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
            if request.get("motion"):
                scene.launch_component.argtypes = [Ids, Size, U32]
                scene.launch_component.restype = F32
                for axis, name in enumerate(CHANNELS):
                    if "observe" not in request or "body." + name in request["observe"]:
                        row["body." + name] = scene.launch_component(ids, 2, axis)
            if request.get("save_pointer"):
                checkpoints.append(dict(snapshot="pointer.1", frames=i+1, generation=generation, scale=scale,
                                        pointer=pointer))
            if "observe" in request:
                row = {k: row[k] for k in request["observe"]}
            observation = {k: exact_number(v) for k, v in row.items()}
            if emit:
                if request.get("profile"):
                    elapsed = perf_counter_ns() - dispatched
                    marks = [read(k) for k in range(markers)] if markers and read(16) == markers else []
                    emit([observation, dispatched - start, elapsed, marks])
                else:
                    emit(observation)
            else:
                rows.append(observation)
        if launch and request.get("save_at") == len(request["commands"]):
            checkpoint = save(len(request["commands"]))
    finally:
        if launch and scene.launch_close(ids, 2) != 1:
            raise ValueError("cannot close world")
    if checkpoint:
        return dict(rows=rows, checkpoint=checkpoint)
    return dict(rows=rows, checkpoints=checkpoints) if request.get("save_pointer") else rows


if __name__ == "__main__":
    if sys.argv[1:] == ["--audit"]:
        sample(json.load(sys.stdin), lambda row: print(json.dumps(row, allow_nan=False), flush=True))
    elif sys.argv[1:] == ["--local-batch"]:
        for line in sys.stdin.buffer:
            print(json.dumps(sample(json.loads(line)), allow_nan=False), flush=True)
    else:
        print(json.dumps(sample(json.load(sys.stdin)), allow_nan=False))
