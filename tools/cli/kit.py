"""Add the optional recorder to a minimal project from a source kit."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile

import diagnostics
import projects
from recording.capabilities import inventory
from recording.install import install


def create(folder, archive):
    if folder.exists() or folder.is_symlink():
        raise ValueError("choose a new project directory")
    archive = archive.resolve(strict=True)
    folder.parent.mkdir(exist_ok=True, parents=True)
    flags = inventory()["pack_flags"]
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        stage = Path(tmp) / "project"
        run = subprocess.run([diagnostics.CLI, "new", stage, "--kit", archive], capture_output=True, text=True)
        if run.returncode:
            raise diagnostics.failure("invalid_kit", run.stderr.strip().removeprefix("bloodsport: "), pack_flags=flags)
        config = json.loads(run.stdout)
        try:
            receipt = install(archive, stage/"recorder", [])
        except subprocess.CalledProcessError:
            raise diagnostics.failure("invalid_kit", "Recorder requires a host kit with both platform adapters.",
                                      pack_flags=flags) from None
        if receipt["archive_sha256"] != config["kit"]["archive_sha256"]:
            raise ValueError("archive changed during recorder installation")
        source = Path(__file__).with_name("recording")
        shutil.copyfile(source/"controls.py.in", stage/"controls.py")
        shutil.copyfile(source/"meter.blood.in", stage/"app/main.blood")
        shutil.copyfile(source/"driver.blood.in", stage/"app/driver.blood")
        config["isolated_sources"].append("app/driver.blood")
        for name in ("meter_host.py", "view.blood", "panel.c", "panel.html"):
            shutil.copyfile(source/(name+".in"), stage/name)
        config["recorder"] = dict(format=inventory()["format"], entry="controls.py",
                                  schema="meter.1", actions=["boost","charge"])
        (stage/projects.CONFIG).write_text(json.dumps(config, indent=2)+"\n")
        stage.rename(folder)
        print(json.dumps(config))
