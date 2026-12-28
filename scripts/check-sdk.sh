#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
export PATH="$PWD/.tools/blood:$PATH"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
python3 scripts/sdk.py "$stage/kit.tar.gz"
python3 scripts/sdk.py "$stage/repeat.tar.gz"
python3 scripts/package_graph.py > "$stage/graph.json"
mkdir -p "$stage/consumer/app"
python3 scripts/sdk.py "$stage/kit.tar.gz" --install "$stage/consumer/sdk" --package platform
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
