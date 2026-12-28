"""Verify CPU and compute routes after running both native and browser fixtures."""
from pathlib import Path
from PIL import Image, ImageChops
import sys

base = Path(__file__).resolve().parents[2] / "target/rig-view"
mesh = "knight" if "--knight" in sys.argv else "preview" if "--preview" in sys.argv else "shell" if "--shell" in sys.argv else "robot"
shadow = 512 if "--low" in sys.argv else 1024
cpu, gpu = [base / f"{mesh}-{skin}-{shadow}" for skin in ["cpu", "gpu"]]


def compare(a, b, label):
    delta = ImageChops.difference(a.convert("RGB"), b.convert("RGB"))
    maximum = max(hi for lo, hi in delta.getextrema())
    assert maximum <= 1, (label, maximum)
    return maximum


maximum = 0
for count in [1, 10, 50]:
    for step in range(4):
        name = f"rig-{count}-{step}.rgba"
        frames = [Image.frombytes("RGBA", (960, 540), (path / name).read_bytes()) for path in (cpu, gpu)]
        maximum = max(maximum, compare(*frames, name))
        if count != 1 and step != 2:
            continue
        page = ["rest", "right", "left", "flat"][step] if count == 1 else str(count)
        region = (0, 80, 960, 475)
        pages = [Image.open(path / f"{page}.png").crop(region) for path in (cpu, gpu)]
        maximum = max(maximum, compare(*pages, page))
        for frame, browser in zip(frames, pages):
            maximum = max(maximum, compare(frame.crop(region), browser, f"{name} vs {page}"))
print(f"{mesh}: 12 native, 6 browser and 12 cross-backend comparisons, max RGB delta {maximum}")
