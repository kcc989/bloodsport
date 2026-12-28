"""Local, script-free play evidence. Suite text is always escaped."""
from html import escape
import hashlib
import json

from adapters import canonical

HEADER = """<!doctype html>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; img-src 'self'; style-src 'unsafe-inline'">
<title>Play timeline</title>
<style>
body{background:#101823;color:#f1f4f8;max-width:68rem;margin:auto;padding:2rem;font:16px/1.5 system-ui}
article{border-top:1px solid #52647a;padding:1rem 0;overflow:auto}
img{float:right;width:42%;margin:0 0 1rem 2rem;border-radius:6px}
h1,h2{line-height:1.25;overflow-wrap:anywhere}code,p{overflow-wrap:anywhere}
.fail{color:#ffada6}.pass{color:#8be7c2}p{margin:.5rem 0}
@media(max-width:700px){img{width:100%;float:none;margin:auto}}
</style>
"""


def write(folder, trace, case, checks, image_stream=None):
    failures = [row for row in checks if not row["pass"]]
    title = f"{trace['example']} / {trace['scenario']}"
    html = [HEADER, f"<h1>{escape(title)}</h1>",
            f"<p>{len(trace['ticks'])} inputs · {len(checks)} checks · {len(failures)} failures</p>"]
    if failures:
        first = min(row["tick"] for row in failures)
        html.append(f'<a class="fail" href="#t{first}">First failure at input {first}</a>')
    by_tick = {}
    for row in checks:
        by_tick.setdefault(row["tick"], []).append(row)
    images = {}
    for i, tick in enumerate(trace["ticks"]):
        html.append(f'<article id="t{i}">')
        path = folder / f"{i:04d}.png"
        if path.is_file() and not path.is_symlink():
            images[path.name] = hashlib.sha256(path.read_bytes()).hexdigest()
            html.append(f'<img src="{path.name}" alt="View after input {i}">')
        html.append(f"<h2>{i} · {escape(canonical(trace['inputs'][i]))}</h2>")
        if "legal" in tick:
            html.append(f"<p>Next legal actions · <code>{escape(canonical(tick['legal']))}</code></p>")
        for obs in tick["streams"]:
            if obs["stream"] == image_stream:
                continue
            html.append(f"<p>{escape(obs['stream'])} <code>{escape(canonical(obs['value']))}</code></p>")
        for row in by_tick.get(i, []):
            label = "Pass" if row["pass"] else "Fail"
            text = f"{label} · {row['stream']} · {row['rule']} {canonical(row['expected'])}"
            html.append(f'<p class="{label.lower()}">{escape(text)}</p>')
        html.append("</article>")
    for key, value in (("trace",trace), ("case",case),
                       ("checks",dict(assertions=checks, screenshots_sha256=images))):
        (folder / (key + ".json")).write_text(json.dumps(value, indent=2, allow_nan=False) + "\n")
    (folder / "timeline.html").write_text("\n".join(html))
