# Integration handoff

The SDK is a set of opt-in libraries. An application supplies state, update
order, policy and host capabilities. Start with the [quickstart](QUICKSTART.md)
or inspect the [selection and grant rules](SDK.md#select-packages).

## Reproduce the checks

Use a clean checkout on Debian 13 x86-64 and the [manual suite
prerequisites](VALIDATION.md#reproduce-the-manual-suite). Run each
block from the repository root at the named revision. The full suite
includes the default checks and SDK archive tests. The Causeway run
covers a later merge independently. Neither test covers subsequent
changes on main.

| Revision | Check | Result |
| --- | --- | --- |
| [c887d6f](https://github.com/kcc989/bloodsport/commit/c887d6f368473926f9a023f1135359e19895ecfd) | Full native and Chromium integration | 332 core and 428 final workspace tests passed in one 755 s run. Native and browser physics each passed 10,000 paired steps. |
| [1de729f](https://github.com/kcc989/bloodsport/commit/1de729f924fd0a5f18c1f288c5d1ac9a3e70e5e9) | Selective Causeway install with `nav_web` | 165 Blood tests and all 12 paired traces passed. The installed files matched the kit after 1,000 more trips and 100 refused swaps. |

```sh
scripts/bootstrap.sh
export PATH="$PWD/.tools/blood:$PATH"
blood run hello.main
BLOODSPORT_FULL_TIMEOUT=1500s scripts/full.sh
```

For the independent application, set up the same tools and use a
Chromium version that implements WebAssembly Promise Integration.
The [paired recipe](../scripts/conformance/causeway#compare-with-chromium)
shows what each receipt and memory sample measures.

```sh
lab=$(mktemp -d)
scripts/conformance/causeway/install.sh "$lab/trip" --web
python3 "$lab/trip/browser.py" --soak 1000 > "$lab/trip/soak.json"
python3 scripts/sdk.py "$lab/trip/kit.tar.gz" --audit "$lab/trip/sdk" \
  --package physics --package bloodsport.nav --package assets --package nav_web \
  | cmp - "$lab/trip/after.json"
```

The browser check took 108 seconds including the initial comparisons
and 731,000 additional ticks. Chromium 156.0.8078.79 reported fixed
application, Rapier and Recast buffer sizes across 41 samples. Collected JS heap grew by
107,048 bytes. These samples do not measure process memory or establish
a 30-minute soak.

## What remains

* [Causeway](../scripts/conformance/causeway) checks delivery, rollback
  and solver continuity. Source geometry stays resident. Suspended HTTP
  requests block simulation progress. The default sphere leaves contact
  for up to 11 ticks at seams.
* [Footwork](../scripts/conformance/steps) still misses the 3 cm planted-foot
  target on the full stress trace. Verify attachment accuracy and motion
  quality on representative clips before relying on the correction.
* Linux rendering used software Vulkan and Chromium SwiftShader.
  [Crossing](../scripts/conformance/crowd#apple-silicon-hardware-run)
  provides a hardware comparison. Measure presentation separately from
  simulation, GPU passes and readback. M4 Pro frame budgets, physical
  input latency and sustained distinct capture rates remain open.
* Use the [acceptance matrix](VALIDATION.md#which-evidence-applies-to-a-release)
  for per-fixture limits. Source kits are for local development. Original
  SDK licensing is undecided.
