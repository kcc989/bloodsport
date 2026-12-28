"""Run after examples/audio/run.sh. Uses an isolated offline browser context."""
from pathlib import Path
import shutil
from playwright.sync_api import sync_playwright

root = Path(__file__).resolve().parents[2]
with sync_playwright() as runner:
    browser = runner.chromium.launch(executable_path=shutil.which("chromium"))
    page = browser.new_page()
    result = page.evaluate("""async ([code, bytes]) => {
        const url = URL.createObjectURL(new Blob([code], {type: "text/javascript"}));
        const audio = await import(url);
        URL.revokeObjectURL(url);
        const ctx = new OfflineAudioContext(2, 18000, 48000);
        const buffer = await ctx.decodeAudioData(new Uint8Array(bytes).buffer);
        const caps = audio.capabilities(ctx);
        if (caps.streaming || !caps.scheduledGain || !caps.scheduledStop) throw Error("caps");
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
    }""", [(root / "backends/audio-web/output.mjs").read_text(),
           list((root / "target/audio.wav").read_bytes())])
    print("Web Audio stereo frame 6000", result, browser.version)
    browser.close()
