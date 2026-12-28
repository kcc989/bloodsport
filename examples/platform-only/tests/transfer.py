"""Drive the local platform demo, save its Blood WASM output, replay in native Blood."""
from pathlib import Path
import os
import struct
import subprocess
from playwright.sync_api import sync_playwright

proof = Path(__file__).resolve().parents[1] / "proof.sh"
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = browser.new_page()
    page.goto("http://127.0.0.1:" + os.getenv("PORT", "8080"))
    page.get_by_role("button", name="Record input").click(timeout=5000)
    page.keyboard.down("Space")
    page.keyboard.down("Space")
    page.keyboard.up("Space")
    page.keyboard.down("k")
    page.keyboard.down("j")
    page.keyboard.down("Space")
    page.keyboard.up("k")
    page.keyboard.up("j")
    page.keyboard.up("Space")
    page.keyboard.down("Space")
    with page.expect_download() as saved:
        page.get_by_role("button", name="Save recording").click()
    page.get_by_text("Presses 3 · Releases 3", exact=True).wait_for(timeout=4000)
    data = saved.value.path().read_bytes()
    browser.close()
magic, version, count, reserved = struct.unpack_from("<4sIII", data)
assert (magic, version, reserved) == (b"BSIR", 65536, 0)
assert len(data) == 16 + 32 * count
records = list(struct.iter_unpack("<QQIIii", data[16:]))
assert [row[0] for row in records] == sorted(row[0] for row in records)
assert all(row[2] == 1 for row in records)
assert [row[3] for row in records if row[3] in (1, 2, 4)] == [1, 1, 2, 1, 1, 1, 2, 2, 2, 1, 4]
run = subprocess.run([proof, "replay"], input=data, capture_output=True, check=True)
text = run.stdout.decode().strip()
print(text)
assert text == f"Events {count} · Presses 3 · Releases 3 · End {records[-1][0]} ns"
bad = subprocess.run([proof, "replay"], input=data[:-1], capture_output=True)
assert bad.returncode != 0 and not bad.stdout, bad
