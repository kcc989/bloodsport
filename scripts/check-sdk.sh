#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.tools/blood:$PATH"
sdk=$PWD/tools/cli/bloodsport
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
tools/cli/bloodsport kit "$stage/kit.tar.gz"
tools/cli/bloodsport kit "$stage/repeat.tar.gz"
tools/cli/bloodsport api --graph > "$stage/graph.json"
mkdir -p "$stage/consumer/app"
tools/cli/bloodsport kit "$stage/kit.tar.gz" --install "$stage/consumer/sdk" --package platform
python3 scripts/test-sdk.py "$stage"
cd "$stage"
cmp kit.tar.gz repeat.tar.gz
tar xzf kit.tar.gz
cd bloodsport
sha256sum --quiet -c SHA256SUMS
blood check
# A client can install one package without bringing the kit workspace along.
cd ../consumer
echo 'Workspace { toolchain: "0.0.25", members: ["app", "sdk/packages/platform"] }' > workspace.blood
echo 'Package { name: "client", entry: "client.main", caps: [.Stdio], deps: [Dep { name: "platform" }] }' > app/package.blood
cat > app/main.blood <<'BLOOD'
namespace client

pub fn main() needs { std.sys.Stdio } fails { std.sys.IoError } {
    let timer = platform.pacer(0u64, 50)
    if platform.pace(mut timer, 45000000u64) is .Some(due) {
        std.sys.Stdio.write_out("periods=${due.elapsed_periods} wait_ns=${due.wait_ns}\n")?
    }
}
BLOOD
blood check
blood build client.main -o client
test "$(./client)" = 'periods=2 wait_ns=15000000'
echo 'Standalone platform consumer passed'

# Exercise an independently selected pair of helpers on both targets.
cd "$stage"
mkdir -p buffer/app
"$sdk" kit extras.tar.gz --install buffer/sdk --package bs_clock --package bs_action
cd buffer
test ! -e sdk/extras/world
echo 'Workspace { toolchain: "0.0.25", members: ["app", "sdk/extras/clock", "sdk/extras/action"] }' > workspace.blood
cat >app/package.blood <<'BLOOD'
Package {
    name: "buffer"
    deps: [Dep { name: "bs_clock" }, Dep { name: "bs_action" }]
    ffi: Ffi { symbols: ["accept"] }
}
BLOOD
cat >app/main.blood <<'BLOOD'
namespace buffer

@export("accept")
pub fn accept(elapsed: u32) -> u32 {
    let window = bs_action.Window { start: 2, duration: 3 }
    if bs_clock.advance(10, 0, elapsed, 10) is .Some(batch) {
        if bs_action.consume(mut window, batch.ticks, true) { return 1 }
    }
    0
}

test "caller chooses tick duration and acceptance window" {
    assert accept(19) == 0 && accept(20) == 1 && accept(49) == 1 && accept(50) == 0
}
BLOOD
blood test
blood build buffer --target wasm32-unknown-unknown --emit cdylib -o window.wasm
node -e '
const app = new WebAssembly.Instance(new WebAssembly.Module(require("fs").readFileSync("window.wasm"))).exports;
app.__wasm_call_ctors?.();
require("node:assert/strict").deepEqual([19,20,49,50].map(ms => app.accept(ms)), [0,1,1,0]);'
echo 'Standalone clock and action window passed'
