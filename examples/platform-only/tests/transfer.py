"""Drive the local platform demo, save its Blood WASM output, replay in native Blood."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

from pathlib import Path
import os
import struct
import tempfile
import subprocess
from playwright.sync_api import sync_playwright

proof = Path(__file__).resolve().parents[1] / "proof.sh"
with sync_playwright() as playwright:
    browser = playwright.chromium.launch(executable_path=os.getenv("CHROMIUM"))
    page = browser.new_page()
    page.goto("http://127.0.0.1:" + os.getenv("PORT", "8080"))
    page.get_by_role("button", name="Record input").click(timeout=5000)
    page.locator("canvas").hover(position={"x": 61, "y": 33})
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
    field = page.get_by_label("Inspect local recording")
    field.set_input_files(saved.value.path())
    page.get_by_text(f"Loaded {(len(data)-16)//32} events · Presses 3 · Releases 3", exact=True).wait_for(timeout=5000)
    page.get_by_text("Touch downs, ups, cancels 0, 0, 0", exact=False).wait_for(timeout=4000)
    field.set_input_files({"name":"bad.bsir", "mimeType":"application/octet-stream", "buffer":data[:-1]})
    page.get_by_text("Invalid recording", exact=True).wait_for(timeout=5000)
    page.evaluate("""async () => {
        const {readSelected} = await import("./host.js");
        const bytes = new File(["abcd"], "sample.bin");
        if ((await readSelected(bytes, 3)).status !== -20) throw Error("Capacity");
        if ((await readSelected("sample.bin", 32)).status !== -2) throw Error("Ambient path");
        if ((await readSelected(new File([], "empty"), 0)).status !== 0) throw Error("Empty");
    }""")
    # Use a real File from a second input so the application's listener cannot
    # consume the request under test. Exercise FileReader abort before onload.
    page.evaluate("document.body.appendChild(Object.assign(document.createElement('input'), {type:'file', id:'bulk'}))")
    bulk = bytes(i % 256 for i in range(164001))
    page.locator("#bulk").set_input_files({"name":"bulk.bin", "mimeType":"application/octet-stream", "buffer":bulk})
    page.evaluate("""async () => {
        const {startSelected, readSelected} = await import("./host.js");
        const file = document.querySelector("#bulk").files[0];
        const check = (ok, name) => { if (!ok) throw Error(name); };
        const request = startSelected(file, file.size);
        const pending = request.next();
        const duplicate = request.next();
        request.cancel();
        check((await duplicate).status === -7, "Concurrent pull");
        check((await pending).status === -8 && (await request.next()).status === -8, "Cancel");
        request.close();
        check((await request.next()).status === -5, "Closed");
        const mid = startSelected(file, file.size);
        check((await mid.next()).status === 65536, "First chunk");
        mid.cancel();
        check((await mid.next()).status === -8, "Midstream cancel");
        mid.close();
        const abort = new AbortController();
        const collected = readSelected(file, file.size, abort.signal);
        abort.abort();
        const cancelled = await collected;
        check(cancelled.status === -8 && !cancelled.bytes, "Discard partial output");
        const fresh = startSelected(file, file.size);
        let total = 0;
        for (;;) {
            const chunk = await fresh.next();
            if (chunk.status === 0) break;
            check(chunk.status > 0 && chunk.status <= 65536 && chunk.status === chunk.bytes.length, "Bounds");
            for (const b of chunk.bytes) check(b === (total++ & 255), "Ordering");
        }
        check(total === file.size, "Length");
        fresh.close();
        const result = await readSelected(file, file.size);
        check(result.status === total && result.bytes.every((v,i) => v === (i & 255)), "Collector restart");
    }""")
    print("Browser FileReader cancellation, restart and 164001 bytes verified")
    page.evaluate("""async () => {
        const {instance} = await WebAssembly.instantiateStreaming(fetch("./button.wasm"));
        const app = instance.exports;
        const ptr = app.blood_alloc(192,16);
        if (!ptr || app.bs_web_record_begin(ptr,176) !== 16) throw Error("Recording init");
        try {
            for (const [source,kind,key,device,time] of [
                [1,15,0,8n,10n], [2,4,0,0n,10n], [1,1,44,0n,10n],
                [1,18,0,8n,11n], [1,2,44,0n,12n]
            ]) {
                if (app.bs_web_record_append(ptr,176,source,kind,key,0,device,time) <= 0)
                    throw Error("Mixed input append");
            }
            const end = ptr + 176;
            for (const [when,expected] of [[12n,"4,1,1"],[10n,"2,1,0"],[11n,"3,1,0"],
                                           [9n,"0,0,0"],[12n,"4,1,1"]]) {
                if (app.bs_web_record_controls(ptr,176,1,when,44,8n,0,end,3)!==1 ||
                    new Uint32Array(app.memory.buffer,end,3).join()!==expected)
                    throw Error("Controller seek at "+when);
            }
        } finally { app.blood_free(ptr,192); }
    }""")
    print("WASM replayed tied keyboard and controller events across a disconnect")
    from preflight import verify_preflight
    verify_preflight(page)
    from gestures import verify_gestures
    verify_gestures(browser, page.url, proof)
    browser.close()
if os.getenv("BS_NATIVE_FILES") == "1":
    with tempfile.TemporaryDirectory() as directory:
        target = Path(directory) / "logs" / "input.bsir"
        target.parent.mkdir()
        target.write_bytes(data)
        loaded = subprocess.run([proof.with_name("read-local.sh"), directory, "logs/input.bsir"],
                                check=True, capture_output=True)
        assert loaded.stdout == data
        data = loaded.stdout
        print("Local asset reader returned identical bytes")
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
moves = sum(row[3] == 3 for row in records)
assert moves > 0
# Append tied reports on two sources, preserving the browser's clock epoch.
extra = [(1, 8, 4, -3), (2, 8, 100, 100), (1, 8, -6, 12),
         (1, 14, 0, -31000), (1, 14, 0, 820), (1, 18, 0, 0)]
sample = bytearray(data)
struct.pack_into("<I", sample, 8, count + len(extra))
for row in extra:
    sample.extend(struct.pack("<QQIIii", records[-1][0], 1, *row))
result = subprocess.run([proof, "samples"], input=sample, capture_output=True, check=True)
print(result.stdout.decode().strip())
assert result.stdout.decode().splitlines()[-1] == (
    f"Moves {moves} · Delta -2,9 · Axis reports 2 · Range -31000..820")
