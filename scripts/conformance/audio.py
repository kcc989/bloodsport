"""Run the audio application outside the checkout with only its selected package."""
import argparse
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys

from build import root


def build(project, archive):
    project.mkdir()
    project = project.resolve()
    sdk = project / "sdk"
    installer = [sys.executable, root / "scripts/sdk.py"]
    if archive is None:
        archive = project / "kit.tar.gz"
        subprocess.run([*installer, archive, "--with-hosts"], timeout=60, check=True)
    select = ["--package", "bloodsport.audio"]
    members = json.loads(subprocess.check_output([*installer, archive, "--install", sdk, *select], timeout=60))
    lock = json.loads(subprocess.check_output([*installer, archive, "--audit", sdk, *select], timeout=60))
    if set(lock["packages"]) != {"audio", "bloodsport.audio"} or set(lock.get("hosts", {})) != {"bloodsport.audio"}:
        raise ValueError("expected an audio-only installation from a kit with Web Audio support")
    # Preserve the example's relative paths for its own browser test.
    app = sdk / "examples/audio"
    app.mkdir(parents=True)
    for pattern in ("*.blood", "browser.py", "check.py", "stream.mjs"):
        for path in (root / "examples/audio").glob(pattern):
            shutil.copy(path, app)
    workspace = ["examples/audio", *[str(Path(p).relative_to("sdk")) for p in members]]
    (sdk / "workspace.blood").write_text(
        'Workspace { toolchain: "0.0.25", members: ' + json.dumps(workspace) + ' }\n')
    target = sdk / "target"
    target.mkdir()
    blood = Path(shutil.which(os.getenv("BLOOD", "blood")) or root / ".tools/blood/blood").resolve()
    env = dict(os.environ, BLOOD=str(blood))
    for args in (["check"], ["test"], ["build", "audio_demo.main", "-o", "target/mix"]):
        subprocess.run([blood, *args], cwd=sdk, check=True, timeout=120, env=env)
    subprocess.run([target / "mix"], cwd=target, timeout=20, check=True)
    subprocess.run([sys.executable, app / "check.py", "output.wav"], cwd=target, timeout=20, check=True)
    shutil.copyfile(target / "output.wav", target / "audio.wav")
    subprocess.run([sys.executable, app / "browser.py"], cwd=sdk, timeout=120, check=True, env=env)
    print(f"Audio workspace passed at {lock['revision']}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--archive", type=Path)
    args = parser.parse_args()
    build(args.project, args.archive)
