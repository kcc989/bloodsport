import { capabilities, observeDevice, openStream, selectDevice } from "./output.mjs";

function check(ok, label) {
  if (!ok) throw new Error(label);
}

export async function testStream() {
  const missing = new DOMException("Unavailable output", "NotFoundError");
  const unavailable = { setSinkId: async () => { throw missing; } };
  let failed = false;
  try { await selectDevice(unavailable, "missing"); }
  catch (error) { failed = error === missing; }
  check(failed, "selection failure swallowed");
  const ctx = new OfflineAudioContext(2, 4096, 48000);
  check(capabilities(ctx).streaming, "AudioWorklet missing");
  check(await selectDevice(ctx, "") === "unsupported", "offline selection");
  const stream = await openStream(ctx, 1024);
  const block = new Float32Array(1024);
  block[0] = 0.75;
  block[1] = -0.25;
  check(!stream.push(Float32Array.of(1)) && !stream.push(Float32Array.of(NaN, 0)), "validation");
  check(stream.push(block), "first block");
  block[0] = -0.5;
  check(stream.push(block) && !stream.push(block), "backpressure");
  check(stream.start(33 / 48000) && !stream.start(0), "one start");
  check(await stream.sync(), "first sync");
  const suspend = ctx.suspend(2048 / 48000);
  const begin = performance.now();
  const render = ctx.startRendering();
  await suspend;
  check(await stream.sync(), "suspended sync");
  const first = stream.stats();
  check(first.consumed === 1024 && first.underruns === 991, JSON.stringify(first));
  block[0] = 0.125;
  check(stream.push(block), "refill");
  check(await stream.sync(), "refill sync");
  await ctx.resume();
  const buffer = await render;
  const elapsed = performance.now() - begin;
  const left = buffer.getChannelData(0), right = buffer.getChannelData(1);
  for (let i = 0; i < left.length; ++i) {
    const expected = i === 33 ? 0.75 : i === 545 ? -0.5 : i === 2048 ? 0.125 : 0;
    check(left[i] === expected && right[i] === (expected ? -0.25 : 0), "frame " + i);
  }
  stream.close();
  check(!stream.push(block) && !stream.close(), "closed stream");

  // A live, silent sink exercises async context control without a physical speaker.
  const live = new AudioContext({ sinkId: { type: "none" } });
  try {
    const changes = [];
    const off = observeDevice(live, (_, type) => changes.push(type));
    const selection = await selectDevice(live, { type: "none" });
    check(selection === (capabilities(live).deviceSelection ? "selected" : "unsupported"), "selection");
    await live.resume();
    await live.suspend();
    for (let i = 0; i < 100 && !changes.includes("statechange"); ++i)
      await new Promise(resolve => setTimeout(resolve, 5));
    check(changes.includes("statechange"), "state event");
    off();
    const count = changes.length;
    live.dispatchEvent(new Event("sinkchange"));
    check(count === changes.length, "unsubscribe");
    await live.close();
    check(await selectDevice(live, "") === "closed", "closed selection");
    return { elapsed, first, selection };
  } finally {
    if (live.state !== "closed") await live.close();
  }
}
