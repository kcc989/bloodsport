"""Check native service name coverage, including calls unused by this client."""
from pathlib import Path
import re
import subprocess
import sys


def check(package, prefix, library):
    root = Path(sys.argv[1]) / "packages" / package
    sources = "\n".join(p.read_text() for p in root.glob("*.blood") if p.name != "package.blood")
    required = set(re.findall(r'=\s*"(' + prefix + r'\w+)"', sources))
    manifest = (root / "package.blood").read_text()
    symbols = re.search(r"symbols\s*:\s*\[([^]]*)\]", manifest)
    allowed = set(re.findall(r'"([^"]+)"', symbols[1])) if symbols else set()
    if not required or (prefix + "*" not in allowed and not required <= allowed):
        raise SystemExit(f"{package} manifest does not cover service names: {sorted(required - allowed)}")
    result = subprocess.run(["nm", "-g", "--defined-only", root / library],
                            text=True, capture_output=True, check=True)
    provided = set(re.findall(r"\b[TW] (" + prefix + r"\w+)$", result.stdout, re.M))
    if required - provided:
        raise SystemExit(f"{package} missing native functions: {sorted(required - provided)}")
    print(f"{package}: {len(required)} native names covered by manifest and archive")


if __name__ == "__main__":
    check("physics", "bsp_", "native/libbloodsport_rapier.a")
    check("nav", "bs_detour_", "lib/libbs_detour.a")
