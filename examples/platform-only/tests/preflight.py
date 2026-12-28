"""Use identical complete files in the native CLI, local file picker and WASM API."""
if not __debug__:
    raise SystemExit("Platform checks require assertions. Remove -O and unset PYTHONOPTIMIZE.")

from pathlib import Path
import struct
import subprocess
import tempfile


def verify_preflight(page):
    def wire(tag=2, version=65536, stamp=20):
        return (struct.pack("<4sIII", b"BSIR", version, 2, 0)
                + struct.pack("<QQIIii", 10, 0, 1, 1, 44, 0)
                + struct.pack("<QQIIii", stamp, 0, 2, tag, 0, 0))

    cases = [
        (wire(), True, 1, ""),
        (wire(28), False, 1, ""),
        (wire(24), True, -5, "Unsupported tag 24 at event 1"),
        (wire(20), False, -4, "Unknown tag 20 at event 1"),
        (wire(0xffffffff), False, -4, "Unknown tag 4294967295 at event 1"),
        (wire(version=65537), False, -2, "Unsupported recording version 65537"),
        (wire(stamp=9), False, -3, "Out of order at event 1"),
        (wire()[:-1], False, -1, "Invalid recording"),
        (wire() + b"x", False, -1, "Invalid recording"),
    ]
    with tempfile.TemporaryDirectory() as tmp:
        cli = Path(tmp) / "reader"
        subprocess.run(["blood", "build", "input_playback.main", "-o", cli], check=True,
                       cwd=Path(__file__).resolve().parents[3])
        for i, (data, legacy, status, message) in enumerate(cases):
            args = [cli, "--legacy"] if legacy else [cli]
            run = subprocess.run(args, input=data, capture_output=True)
            page.locator("#legacy").set_checked(legacy)
            page.locator("#summary").evaluate("el => el.textContent = ''")
            page.locator("#file").set_input_files({
                "name": f"case{i}.bsir", "mimeType": "application/octet-stream", "buffer": data})
            if status == 1:
                assert run.returncode == 0 and b"Presses 1" in run.stdout, run
                message = "Loaded 1 events · Presses 1 · Releases 0"
            else:
                assert run.returncode and not run.stdout and message.encode() in run.stderr, run
            page.get_by_text(message, exact=True).wait_for(timeout=4000)
            if status < 0:
                assert page.locator("#gestures").text_content() == ""
        verify_integrity(page, cli)
    page.evaluate("""async cases => {
        const {instance} = await WebAssembly.instantiateStreaming(fetch("./button.wasm"));
        const app = instance.exports, p = app.blood_alloc(192,16);
        if (!p || app.bs_web_record_tags(3)!==0) throw Error("Tag negotiation");
        try {
            for (const [data,legacy,status] of cases) {
                new Uint8Array(app.memory.buffer,p,data.length).set(data);
                const mask = app.bs_web_record_tags(legacy ? 1 : 2);
                if (app.bs_web_record_preflight(p,data.length,mask,p+96,5)!==status)
                    throw Error("Preflight status "+status);
                if (status===1 || status===-5) continue;
                const output = new Uint32Array(app.memory.buffer,p+128,11);
                output.fill(777);
                if (app.bs_web_record_controls(p,data.length,1,10n,44,1n,0,p+128,3)!==-1 ||
                    app.bs_web_record_gestures(p,data.length,1,10n,p+128,11)!==-1 ||
                    !output.every(x => x===777)) throw Error("Partial output");
            }
        } finally { app.blood_free(p,192); }
    }""", [[list(data), legacy, status] for data, legacy, status, _ in cases])
    print("Native and WASM preflight agreed on nine files, including invalid other-source tails")


def verify_integrity(page, cli):
    import random
    import zlib

    def run(command, data):
        return subprocess.run([cli, command], input=data, capture_output=True, timeout=5)

    def pack(data):
        return data + struct.pack("<4sII", b"BSIC", 65536, zlib.crc32(data))

    # A real download and native --pack must match an independent implementation.
    page.locator("#legacy").uncheck()
    page.locator("#checked").check()
    page.get_by_role("button", name="Record input").click()
    page.keyboard.press("Space")
    with page.expect_download() as output:
        page.get_by_role("button", name="Save recording").click()
    assert output.value.suggested_filename == "input.bsic"
    checked = output.value.path().read_bytes()
    raw = checked[:-12]
    assert pack(raw) == checked == run("--pack", raw).stdout
    assert run("--checked", checked).returncode == 0
    field = page.locator("#file")
    field.set_input_files(output.value.path())
    page.locator("#summary").filter(has_text="Loaded").wait_for(timeout=4000)

    def replace(offset, value):
        buf = bytearray(raw)
        struct.pack_into("<I", buf, offset, value)
        return bytes(buf)

    last = len(raw) - 32
    bad_source = replace(last + 16, 2)
    axis = bytearray(replace(last + 20, 14))
    struct.pack_into("<ii", axis, last + 24, 0, -32768)
    rejected = f"Rejected payload at event {(last - 16)//32}"
    for payload in [bad_source, axis]:
        result = run("--pack", payload)
        assert result.returncode and not result.stdout and rejected.encode() in result.stderr
    for i, (sample, reason) in enumerate([
        (raw, "Recording integrity check failed"),
        (checked[:-1], "Recording integrity check failed"),
        (raw + b"BSIC" + struct.pack("<I", 65537) + checked[-4:], "Recording integrity check failed"),
        (bad_source + checked[-12:], "Recording integrity check failed"),
        (pack(bad_source), rejected), (pack(axis), rejected),
    ]):
        result = run("--checked", sample)
        assert result.returncode and not result.stdout and reason.encode() in result.stderr, result
        page.locator("#summary").evaluate("el => el.textContent = ''")
        field.set_input_files({"name":f"bad{i}.bsic","mimeType":"application/octet-stream","buffer":sample})
        page.get_by_text(reason, exact=True).wait_for(timeout=4000)
        assert not page.locator("#gestures").text_content()

    # Deterministic corruption and re-checksummed malformed headers/tags.
    rng = random.Random(812)
    for _ in range(64):
        buf = bytearray(checked)
        buf[rng.randrange(len(buf))] ^= 1 << rng.randrange(8)
        result = run("--checked", buf)
        assert result.returncode and not result.stdout
        foreign = pack(replace(last + 20, rng.randrange(29, 2**32)))
        result = run("--checked", foreign)
        assert result.returncode and not result.stdout
    page.evaluate("""async bytes => {
        const {instance} = await WebAssembly.instantiateStreaming(fetch("./button.wasm"));
        const app = instance.exports, p = app.blood_alloc(bytes.length,8);
        try {
            const view = new Uint8Array(app.memory.buffer,p,bytes.length);
            view.set(bytes);
            for (let i=0;i<bytes.length;i++) {
                if (app.bs_web_record_verify(p,i)===1) throw Error("truncation accepted");
                for (let mask=1;mask<256;mask*=2) {
                    view[i] ^= mask;
                    if (app.bs_web_record_verify(p,bytes.length)===1) throw Error("mutation accepted");
                    view[i] ^= mask;
                }
            }
        } finally { app.blood_free(p,bytes.length); }
    }""", list(checked))
    page.locator("#checked").uncheck()
    print("Checked download, native pack, zlib parity, payload policies and corruption sweep passed")
