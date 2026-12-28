// Probe the compiled application boundary before requesting a device.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";

const bytes = readFileSync("target/relay/web/mission.wasm");
const module = new WebAssembly.Module(bytes);
// The application holds its physics. It asks nothing from the page.
assert.deepEqual(WebAssembly.Module.imports(module), []);
const app = new WebAssembly.Instance(module).exports;
app.__wasm_call_ctors?.();
assert.equal(app.relay_abi(), 65536);
for (const name of ["relay_open","relay_route","relay_close","relay_key","relay_place",
                    "relay_step","relay_support","relay_group_open","relay_group_step",
                    "relay_group_contacts","relay_group_close","rig_load","rig_frame","blood_alloc","blood_free"]) {
  assert.equal(typeof app[name], "function", name);
}
const lock = JSON.parse(readFileSync("sdk/sdk.lock.json"));
console.log(JSON.stringify({revision:lock.revision, archive:lock.archive_sha256,
  relayAbi:app.relay_abi(),sha256:{mission:createHash("sha256").update(bytes).digest("hex")}},null,2));
