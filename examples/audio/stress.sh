#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -r vendor/blood/pkg/audio "$work/audio"
mkdir "$work/demo" "$work/spatial"
cp packages/audio/*.blood "$work/spatial/"
sed '/ffi: Ffi/d' examples/audio/package.blood > "$work/demo/package.blood"
sed 's/pub fn stress()/pub fn main()/' examples/audio/stress.blood > "$work/demo/main.blood"
(
    cd "$work"
    echo 'Workspace { toolchain: "0.0.25", members: ["audio", "spatial", "demo"] }' > workspace.blood
    "$blood" check
    "$blood" build audio_demo.main --release -o stress
    python3 - <<'PY'
import resource
import os

def limit():
    cap = 128 * 1024**2
    resource.setrlimit(resource.RLIMIT_AS, (cap, cap))

pid = os.fork()
if pid == 0:
    limit()
    os.execl("./stress", "./stress")
_, status, usage = os.wait4(pid, 0)
assert status == 0, status
print("Linux native peak KiB including launcher", usage.ru_maxrss)
PY
)
node --expose-gc --max-old-space-size=64 examples/audio/stress.mjs
