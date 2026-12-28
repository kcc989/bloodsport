import assert from "node:assert/strict";
import {samplePads, Kind, eventQueue} from "../../../backends/platform-web/host.js";

const result = [], previous = new Map();
const pad = {
  index: 2, connected: true, mapping: "standard",
  axes: [0, -1], buttons: [{pressed: true}],
};
const sample = devices => samplePads(previous, devices, (...event) => result.push(event));
sample([null, pad]);
sample([pad]);
pad.buttons[0].pressed = false;
pad.axes[1] = 0;
sample([pad]);
sample([]);
assert.deepEqual(result, [
  [Kind.PadAdded, 0, 0, 2], [Kind.PadAxis, 1, -32767, 2], [Kind.PadDown, 0, 0, 2],
  [Kind.PadAxis, 1, 0, 2], [Kind.PadUp, 0, 0, 2], [Kind.PadRemoved, 0, 0, 2],
]);
assert.equal(previous.size, 0);

result.length = 0;
pad.buttons[0].pressed = true;
sample([{...pad, id:"first"}]);
sample([{...pad, id:"replacement"}]);
sample([{...pad, id:"replacement", buttons:[]}]);
sample([{...pad, mapping:""}]);
assert.deepEqual(result.map(([kind]) => kind), [
  Kind.PadAdded, Kind.PadDown, Kind.PadRemoved,
  Kind.PadAdded, Kind.PadDown, Kind.PadRemoved,
  Kind.PadAdded, Kind.PadRemoved,
]);
assert.equal(previous.size, 0);

for (const capacity of [0,-1,0.5,1048577]) assert.throws(()=>eventQueue(capacity),RangeError);
const q=eventQueue(2);
const event=(kind,t_ns)=>({kind,t_ns});
assert.equal(q.offer(event(Kind.Down,4n)),"accepted");
assert.equal(q.offer(event(Kind.Relative,4n)),"accepted");
const release=event(Kind.Blur,5n);
assert.equal(q.offer(release),"full");
assert.equal(q.take().kind,Kind.Down);
assert.equal(q.offer(release),"accepted");
assert.equal(q.take().kind,Kind.Relative);
assert.equal(q.take(),release);
assert.equal(q.offer(event(Kind.Down,1n)),"out-of-order");
assert.equal(q.offer(event(Kind.Focus,6n)),"accepted");
assert.equal(q.discard(),1);
assert.equal(q.take(),null);
assert.deepEqual(q.pressure(),{capacity:2,pending:0,highWater:2,fullAttempts:1,
  clockRejections:1,discarded:1,oldestNs:null});
