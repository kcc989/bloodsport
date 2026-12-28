# Scheduled Web Audio output

Import `play` and `capabilities` from `output.mjs`. Supply an existing
AudioContext or OfflineAudioContext and decoded AudioBuffer. The application
owns permission, resume, destination routing and context shutdown. A live
browser may require a user gesture before resume. The adapter never resumes
a suspended context.

```js
const buffer = await context.decodeAudioData(wavBytes);
const t = context.currentTime + 0.05;
const voice = play(context, buffer, t, 0.5);
voice.setGain(0.25, t + 0.1);
voice.stop(t + 0.15);
```

Use absolute context seconds and nonnegative linear gain. The optional fifth
argument routes to an application bus. Stop follows AudioBufferSourceNode
semantics, so a later call replaces a pending stop. On the ended event the
adapter disconnects both nodes and future updates return false. Release voice
references after use. Discard all outstanding voices on context shutdown.
No streaming or device selection is provided.

Run `examples/audio/run.sh` then `python3 examples/audio/browser.py` from
the root with Playwright for Python and Chromium. This verifies the native
Blood WAV in a real browser's offline renderer, including channel values,
start, gain change, early stop and stale voice behavior. No WASM module or
physical output device is involved. Tested with Playwright 1.62.0 and
Chromium 156.0.8078.79 on Linux.
