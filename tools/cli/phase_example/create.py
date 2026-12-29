"""Generate an independent, editable example through the public CLI."""
import json
from pathlib import Path
import shutil
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def create(root):
    subprocess.run([HERE.parent / "bloodsport", "new", root, "--template", "graphics"],
                   check=True, stdout=subprocess.DEVNULL)
    app = root / "app"
    shutil.copyfile(HERE / "markers.c", app / "markers.c")
    shutil.copyfile(HERE / "markers.blood.in", app / "markers.blood")
    package = app / "package.blood"
    manifest = package.read_text().replace('symbols: ["draw_frame"]', '''
        common: Link { ld_flags: ["--allow-undefined", "--export-memory"] }
        linux: Link { lib_dirs: ["native"], libs: ["bs_markers"] }
        macos: Link { lib_dirs: ["native"], libs: ["bs_markers"] }
        symbols: ["draw_frame", "bs_profile_*"]''')
    package.write_text(manifest)
    (app / "package.native").write_text("".join(
        line for line in manifest.splitlines(True) if "common: Link" not in line))
    # Only an exported function can call the exported marker, so the frame function is the export here.
    (app / "exports.blood").unlink()
    source = app / "lib.blood"
    source.write_text(source.read_text().replace("pub fn frame(", '@export("draw_frame")\npub fn frame(')
                      .replace("    let r =", "    mark(0)\n    let r =")
                      .replace("    gfx.submit(", "    mark(1)\n    mark(2)\n    let sent = gfx.submit(")
                      .replace("    })\n", "    })\n    mark(3)\n    sent\n"))
    web = root / "web/index.html"
    web.write_text(web.read_text().replace('fetch("./draw.wasm"));', '''fetch("./draw.wasm"), {
    env: {
      bs_profile_mark: slot => window.bloodsportMark?.(slot) ?? 0,
      bs_profile_sample: () => 0n
    }
  });'''))
    path = root / "bloodsport.json"
    config = json.loads(path.read_bytes())
    config["audit"].update(phases={"step": "draw"}, subphases=[
        {"label": "radius", "kind": "work"}, {"label": "submit", "kind": "work"}])
    config["isolated_sources"].remove("app/exports.blood")
    config["isolated_sources"].extend(["app/markers.c", "app/markers.blood", "app/package.native"])
    path.write_text(json.dumps(config, indent=2) + "\n")


if __name__ == "__main__":
    create(Path(sys.argv[1]))
