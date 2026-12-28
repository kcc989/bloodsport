#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
sdk=$(cd "${RIG_SDK:-$root}" && pwd)
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
if [[ -n ${RIG_SDK:-} ]]; then
  # Selective kits contain the extracted sources and their checksums.
  # The extraction script and complete upstream snapshot live in the checkout.
  test -f "$sdk/sdk.lock.json"
  (cd "$sdk" && shasum -a 256 -c SHA256SUMS >/dev/null)
  for file in backends/gfx-web/lit.{js,wgsl} backends/gfx-wgpu/{lit,resources,capture}.h backends/gfx-native/lit.blood; do
    test -f "$sdk/$file" || { echo "Missing $file. Install the lit and native gfx adapters." >&2; exit 1; }
  done
else
  python3 backends/bloodshot-core/verify.py
fi
out=$root/target/rig-view
library=librig.so
if [[ $(uname -s) == Darwin ]]; then library=librig.dylib; fi
if [[ ${1:-} == --metal ]]; then out=$root/target/rig-view-metal; fi
mkdir -p "$out"/web
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R "$sdk/backends/bloodshot-core" "$sdk/packages"/{assets,gfx,animation} "$stage/"
mkdir "$stage/demo"
cp examples/rig-view/*.blood "$stage/demo/"
cd "$stage"
echo 'Workspace { toolchain: "0.0.25", members: ["bloodshot-core","assets","animation","gfx","demo"] }' > workspace.blood
"$blood" check
"$blood" test
if [[ ${1:-} == --metal ]]; then
  "$blood" build rig_view --target macos-arm64 --emit cdylib --emit-header "$out/rig.h" -o "$out/librig.dylib"
else
  "$blood" build rig_view --target wasm32-unknown-unknown --emit cdylib -o "$out/web/rig.wasm"
  "$blood" build rig_view --emit cdylib --emit-header "$out/rig.h" -o "$out/$library"
fi
cd "$root"
python3 examples/rig-view/fixture.py > "$out/web/robot.glb"
python3 examples/skin/fixture.py "$out/web/shell.glb"
cp examples/rig-view/{index.html,app.js,compact.html,compact.js,dense.js} "$sdk/backends/gfx-web"/lit.{js,wgsl} "$sdk/vendor/bloodshot"/{LICENSE,THIRD-PARTY-NOTICES.md} "$out/web/"
