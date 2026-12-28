"""Check an installed recorder against its local receipt before importing it."""
import hashlib
import json
from pathlib import Path

FORMAT = "bloodsport.recorder-kit.1"


def inventory(root):
    result = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if path.is_symlink():
            raise ValueError(f"unexpected link: {relative}")
        if path.is_dir() or relative.as_posix() == "recorder.json":
            continue
        if not path.is_file():
            raise ValueError(f"unexpected entry: {relative}")
        if relative.parent.name == "__pycache__" and path.suffix == ".pyc":
            continue
        result[relative.as_posix()] = hashlib.sha256(path.read_bytes()).hexdigest()
    return result


def verify(root):
    receipt = root/"recorder.json"
    if not receipt.is_file() or receipt.is_symlink():
        raise ValueError("expected the installed recorder receipt")
    lock = json.loads(receipt.read_bytes())
    files = inventory(root)
    if not isinstance(lock, dict) or lock.get("format") != FORMAT or not isinstance(lock.get("files"), dict):
        raise ValueError("invalid recorder receipt")
    expected = lock["files"]
    host = json.loads((root/"sdk/sdk.lock.json").read_bytes())
    if lock["archive_sha256"] != host["archive_sha256"]:
        raise ValueError("wrong SDK archive")
    for name in sorted(set(files) | set(expected)):
        if name not in files or files[name] != expected.get(name):
            raise ValueError(f"missing, changed or unexpected file: {name}")
    return dict(format=FORMAT, files=len(files), examples=lock["examples"],
                archive_sha256=lock["archive_sha256"])


if __name__ == "__main__":
    try:
        print(json.dumps(verify(Path(__file__).resolve().parents[3])))
    except (KeyError, OSError, ValueError) as error:
        raise SystemExit(str(error))
