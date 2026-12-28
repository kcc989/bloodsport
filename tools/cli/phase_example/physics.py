"""Create independent, editable source-kit projects with a reproducible sensing fault."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent
CLI = HERE.parent / "bloodsport"
DRIVE = ["fall"]*5 + ["launch", "fall", "fall"]
FRAME = """@export("launch_frame")
pub fn frame(ids: [u32], mut output: [gfx.Triangle], width: u32, height: u32,
             ticks: u32, jump: u32) -> i32 {
    if ids.len() < 2 || output.len() == 0 || ticks > 8 || jump > 1 { return -1 }
    if width == 0 || height == 0 { return 0 }
    let .Some(w) = world(ids) else { return -1 }
    mark(0)
    let .Some(ball) = w.body_at(1) else { return -1 }
    let .Some(before) = w.position(ball) else { return -1 }
    if jump == 1 && before.y < 0.30 && !w.set_velocity(ball, physics.Vector { y: 6.8 }) { return -3 }
    mark(1)
    mark(2)
    for _ in 0..ticks { if !w.step(1.0 / 60.0, 1) { return -3 } }
    mark(3)
    mark(4)
    let .Some(after) = w.position(ball) else { return -1 }
    let position = after.y
    let scans: u32 = 1
    for _ in 0..scans {
        let ground = w.filtered_ray(after, physics.Vector { y: -1.0 }, 8.0, physics.Filter { exclude: .Some(ball) })
        if ground is .None { return -4 }
    }
    mark(5)
    mark(6)
    let x = width.to_f32() * 0.5
    let scale = std.num.min<f32>(width.to_f32(), height.to_f32())
    let center = height.to_f32() * 0.9 - position * scale * 0.28
    let r = scale * 0.07
    let count = gfx.submit(mut output, width, height, gfx.Triangle {
        xy: [x, center - r, x - r, center + r, x + r, center + r]
        ink: [0.86, 1.0, 0.48, 1.0, 0.12, 0.90, 0.80, 1.0, 0.32, 0.51, 1.0, 1.0]
    })
    mark(7)
    if count != 1 { return -3 }
    return 1
}
"""


def create(root, archive):
    root.mkdir()
    old = root / "reference"
    subprocess.run([CLI, "new", old, "--template", "physics", "--kit", archive],
                   check=True, stdout=subprocess.DEVNULL)
    app = old / "app"
    for filename in ("package.blood", "package.native"):
        path = app / filename
        # The page gives the clock of the markers.
        link = 'common: Link { ld_flags: ["--allow-undefined", "--export-memory"] }\n        ' if filename == "package.blood" else ""
        path.write_text(path.read_text().replace('symbols: ["launch_*"]', link +
            'linux: Link { lib_dirs: ["native"], libs: ["bs_markers"] }\n'
            '        symbols: ["launch_*", "bs_profile_*"]'))
    (app / "markers.blood").write_text((HERE / "markers.blood.in").read_text().replace("namespace draw", "namespace launch"))
    (app / "markers.c").write_text("#define PROFILE_THREAD_CPU\n" + (HERE / "markers.c").read_text())
    path = app / "scene.blood"
    before, rest = path.read_text().split('@export("launch_frame")')
    after = rest[rest.index('/// Bit 0'):]
    plain = "".join(line for line in FRAME.splitlines(True) if not line.strip().startswith("mark("))
    plain = plain.replace('"launch_frame"', '"launch_plain"').replace("fn frame(", "fn plain(")
    path.write_text(before + FRAME + "\n" + plain + "\n" + after)
    web = old / "web/index.html"
    page = web.read_text()
    load = 'load("./scene.wasm")'
    if page.count(load) != 1:
        raise ValueError("the physics page changed")
    web.write_text(page.replace(load, """load("./scene.wasm", {env:{
    bs_profile_mark: slot => window.bloodsportMark?.(slot) ?? 0,
    bs_profile_sample: () => 0n
  }})"""))
    path = old / "bloodsport.json"
    config = json.loads(path.read_bytes())
    config["audit"].update(inputs={"fall": {"steps": 8}, "launch": {"steps": 8, "key": "Space"}},
                           phases={"input": "dispatch", "step": "frame"},
                           subphases=[dict(label=k, kind="work") for k in ("controls", "solver", "sense", "geometry")])
    config["audit"]["invariants"].update(height=dict(stream="y", within=[0, 220]),
                                         time=dict(stream="tick", within=[1, 256]))
    config["isolated_sources"].extend(["app/markers.c", "app/markers.blood"])
    path.write_text(json.dumps(config, indent=2) + "\n")
    shutil.copytree(old, root / "candidate")
    path = root / "candidate/app/scene.blood"
    path.write_text(path.read_text().replace("scans: u32 = 1", "scans: u32 = if jump == 1 { 1200000 } else { 1 }"))
    (root / "drive.json").write_text(json.dumps(DRIVE))


if __name__ == "__main__":
    create(Path(sys.argv[1]), Path(sys.argv[2]))
