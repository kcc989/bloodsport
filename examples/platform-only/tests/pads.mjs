import assert from "node:assert/strict";
import {samplePads, Kind} from "../../../backends/platform-web/host.js";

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
