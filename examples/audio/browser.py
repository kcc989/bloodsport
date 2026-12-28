"""Run after examples/audio/run.sh. Uses an isolated offline browser context."""
from pathlib import Path
import shutil
import os
import subprocess
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from threading import Thread
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[2]
subprocess.run([os.environ.get("BLOOD", root / ".tools/blood/blood"), "build",
                "audio_demo", "--target", "wasm32-unknown-unknown", "--emit",
                "cdylib", "-o", "target/voices.wasm"], cwd=root, check=True)
with sync_playwright() as runner:
    browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page()
    modules = {
        "output.mjs": root / "backends/audio-web/output.mjs",
        "queue-processor.mjs": root / "backends/audio-web/queue-processor.mjs",
        "voices.wasm": root / "target/voices.wasm",
        "stream.mjs": root / "examples/audio/stream.mjs",
        "pcm16.mjs": root / "backends/audio-web/pcm16.mjs",
        "audio.wav": root / "target/audio.wav",
        "spatial.wav": root / "target/spatial.wav",
    }

    class Modules(BaseHTTPRequestHandler):
        def do_GET(self):
            if self.path == "/":
                content, mime = b"<title>Audio proof</title>", "text/html"
            elif self.path[1:] in modules:
                content, mime = modules[self.path[1:]].read_bytes(), "text/javascript"
            else:
                self.send_error(404)
                return
            if self.path == "/voices.wasm":
                mime = "application/wasm"
            self.send_response(200)
            self.send_header("Content-Type", mime)
            self.end_headers()
            self.wfile.write(content)

        def log_message(self, *args):
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Modules)
    Thread(target=server.serve_forever, daemon=True).start()
    page.goto(f"http://127.0.0.1:{server.server_port}/")
    result = page.evaluate("""async bytes => {
        const audio = await import("./output.mjs");
        const ctx = new OfflineAudioContext(2, 18000, 48000);
        const buffer = await ctx.decodeAudioData(new Uint8Array(bytes).buffer);
        const { instance } = await WebAssembly.instantiateStreaming(fetch("./voices.wasm"));
        const api = instance.exports;
        api.__wasm_call_ctors?.();
        const ptr = api.blood_alloc(bytes.length, 16);
        const out = api.blood_alloc(buffer.length * 8, 16);
        if (!ptr || !out) throw Error("allocation");
        try {
            new Uint8Array(api.memory.buffer, ptr, bytes.length).set(bytes);
            const frames = api.bs_import_pcm(ptr, bytes.length, out, buffer.length * 2);
            if (Number(frames) !== buffer.length) throw Error("frame count");
            const decoded = new Float32Array(api.memory.buffer, out, buffer.length * 2);
            const pcm = new DataView(new Uint8Array(bytes).buffer);
            for (let ch = 0; ch < 2; ++ch) {
                const ref = buffer.getChannelData(ch);
                for (let i = 0; i < buffer.length; ++i) {
                    const v = decoded[2*i+ch];
                    const expected = pcm.getInt16(44 + 4*i + 2*ch, true) / 32768;
                    // Chromium uses 32767 for positive PCM16. Blood uses 32768.
                    if (v !== expected || Math.abs(v-ref[i]) > 1/32768)
                        throw Error("PCM16 import at " + i);
                }
            }
        } finally {
            api.blood_free(out, buffer.length * 8);
            api.blood_free(ptr, bytes.length);
        }
        const caps = audio.capabilities(ctx);
        if (!caps.streaming || !caps.scheduledGain || !caps.scheduledStop) throw Error("caps");
        let refused = false;
        try { audio.play(ctx, buffer, -1); }
        catch (e) { refused = e instanceof RangeError; }
        if (!refused) throw Error("invalid start accepted");
        const voice = audio.play(ctx, buffer, 0.05);
        voice.setGain(0.5, 0.1);
        const stopped = audio.play(ctx, buffer, 0.2);
        stopped.stop(0.22);
        const output = await ctx.startRendering();
        const left = output.getChannelData(0);
        const right = output.getChannelData(1);
        if (Math.abs(left[3600]) > 0.00004 || left[6000] !== buffer.getChannelData(0)[3600] * 0.5 ||
            right[6000] !== buffer.getChannelData(1)[3600] * 0.5 || left[13200] !== 0) throw Error([left[3600], left[6000], right[6000], left[13200]]);
        for (let i = 0; i < 100 && !(voice.ended && stopped.ended); i++)
            await new Promise(resolve => setTimeout(resolve, 10));
        if (!voice.ended || !stopped.ended || voice.stop(0.4) || stopped.setGain(1, 0.4))
            throw Error("stale voice");
        return [left[6000], right[6000]];
    }""", list((root / "target/audio.wav").read_bytes()))
    print("Web Audio stereo frame 6000", result, browser.version)
    print("Web Audio stream", page.evaluate("""async () => Promise.race([
        (await import('./stream.mjs')).testStream(),
        new Promise((_, reject) => setTimeout(() => reject(Error('stream timeout')), 15000))
    ])"""))
    server.shutdown()
    server.server_close()
    browser.close()
