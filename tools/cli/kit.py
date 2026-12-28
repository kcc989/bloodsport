"""Connect public CLI starters with the checkout's source installer and lock."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile

import diagnostics

ROOT = Path(__file__).resolve().parents[2]
SCRIPTS = ROOT / "scripts"
# Only import trusted checkout code, never scripts from a queried workspace.
sys.path.insert(0, str(SCRIPTS))
try:
    import sdk
finally:
    sys.path.pop(0)


def options(name):
    if name in sdk.PUBLIC:
        return []
    if name in sdk.COMBINED:
        return ["--with-hosts", "--with-extras"]
    if name in sdk.HOST_PACKAGES:
        return ["--with-hosts"]
    if name in sdk.EXTRAS:
        return ["--with-extras"]
    return None


def create(folder, template, archive, recorder=False):
    import projects
    if folder.exists() or folder.is_symlink():
        raise ValueError("choose a new project directory")
    archive = archive.resolve(strict=True)
    folder.parent.mkdir(exist_ok=True, parents=True)
    with tempfile.TemporaryDirectory(dir=folder.parent) as tmp:
        stage = Path(tmp) / "project"
        stage.mkdir()
        config = projects.populate(stage, template, archive)
        if recorder:
            from recording.install import install as add_recorder
            from recording.capabilities import inventory
            try:
                receipt = add_recorder(archive, stage/"recorder", [])
            except subprocess.CalledProcessError:
                raise diagnostics.failure("invalid_kit", "Recorder requires a host kit with both platform adapters.",
                                          pack_flags=inventory()["pack_flags"]) from None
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


def install(folder, archive, dependencies, graphics):
    names = {path: name for name, path in {**sdk.PACKAGES, **sdk.EXTRAS, **sdk.HOST_PACKAGES}.items()}
    selection = [part for dep in dependencies for part in ("--package", names[dep])]
    if graphics:
        selection.extend(["--gfx-adapter", "triangle"])
    dest = folder / "sdk"
    command = [sys.executable, SCRIPTS / "sdk.py", archive]
    run = subprocess.run([*command, "--install", dest, *selection], capture_output=True)
    sys.stderr.buffer.write(run.stderr)
    if run.returncode:
        lines = run.stderr.decode(errors="replace").strip().splitlines()
        message = lines[-1] if lines else "install failed"
        requested = [names[path] for path in dependencies]
        flags = {flag for name in requested for flag in options(name)}
        if graphics:
            flags.add("--with-hosts")
        missing = [name for name in requested if repr(name) in message and "package unavailable" in message]
        diagnostics.note("missing_package" if missing else "invalid_kit", message,
                         missing=missing, requested=requested, pack_flags=sorted(flags))
        run.check_returncode()
    members = json.loads(run.stdout)
    lock = json.loads(subprocess.check_output([*command, "--audit", dest, *selection]))
    provenance = {k: lock[k] for k in ("revision", "archive_sha256", "requested")}
    if "physics" in lock["requested"]:
        provenance["selection_sha256"] = hashlib.sha256((dest / "SHA256SUMS").read_bytes()).hexdigest()
    return members, provenance
