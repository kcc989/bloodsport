// Probe the compiled application boundary before requesting a device.
import assert from "node:assert/strict";
import {readFileSync} from "node:fs";
import {createHash} from "node:crypto";
import {navigationHost} from "./target/relay/web/host.mjs";

const hashes = {};
function read(name, names) {
  const bytes = readFileSync("target/relay/web/" + name + ".wasm");
  const module = new WebAssembly.Module(bytes);
  hashes[name] = createHash("sha256").update(bytes).digest("hex");
  const imports = WebAssembly.Module.imports(module);
  assert.deepEqual(imports.map(x => [x.module,x.kind,x.name]).sort(),
    names.map(name => ["env","function",name]).sort());
  return module;
}

const solver = new WebAssembly.Instance(read("solver", [])).exports;
const mission = read("mission", ["bsp_close","bsp_component","bsp_insert",
  "bsp_step","bsp_velocity","bsp_world"]);
// Direct WASM function imports enforce signatures as well as names.
assert.throws(() => new WebAssembly.Instance(mission,
  {env:{...solver,bsp_world:solver.bsp_close}}), WebAssembly.LinkError);
const app = new WebAssembly.Instance(mission, {env:solver}).exports;
app.__wasm_call_ctors?.();
assert.equal(app.relay_abi(), 65536);
for (const name of ["relay_open","relay_close","relay_key","relay_place",
                    "relay_step","relay_support","rig_load","rig_frame","blood_alloc","blood_free"]) {
  assert.equal(typeof app[name], "function", name);
}
const host = navigationHost(() => nav.memory);
const queries = Object.keys(host.imports);
assert.ok(queries.every(name => name.startsWith("bs_web_nav_")));
const nav = new WebAssembly.Instance(read("nav", queries), {env:host.imports}).exports;
assert.equal(typeof nav.bs_web_nav_query, "function");
assert.equal(typeof nav.bs_web_nav_close, "function");
const lock = JSON.parse(readFileSync("sdk/sdk.lock.json"));
console.log(JSON.stringify({revision:lock.revision, archive:lock.archive_sha256,
  relayAbi:app.relay_abi(),sha256:hashes},null,2));
