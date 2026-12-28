#!/usr/bin/env bash
# Build the existing paint consumer using only the selected install for SDK sources.
set -euo pipefail
fail() { printf '%s\n' "$*" >&2; exit 1; }
[[ $# == 1 && -n $1 ]] || fail 'Usage: scripts/conformance/materials.sh NEW_DIRECTORY'
[[ ! -e $1 && ! -L $1 ]] || fail 'Choose a new project directory.'
out=$(realpath -m -- "$1")
root=$(cd "$(dirname "$0")/../.." && pwd -P)
[[ "$out/" != "$root/"* ]] || fail 'Choose a destination outside the SDK checkout.'
[[ -x /usr/bin/chromium ]] || fail 'The paint checker needs /usr/bin/chromium.'
python3 -c 'import numpy, PIL, playwright.sync_api'
[[ ! -d /usr/lib/llvm-19/bin ]] || export PATH="/usr/lib/llvm-19/bin:$PATH"
if [[ -z ${WGPU_HOME:-} ]]; then
    WGPU_HOME=$root/.tools/wgpu-v29.0.1.1
    [[ -d $WGPU_HOME ]] || "$root/scripts/wgpu.sh"
fi
WGPU_HOME=$(realpath "$WGPU_HOME")
export WGPU_HOME
[[ -x $root/.tools/blood/blood ]] || "$root/scripts/bootstrap.sh"
export PATH="$root/.tools/blood:$PATH"
export BLOOD="$root/.tools/blood/blood"
mkdir -- "$out"
cd "$out"
sdk=$root/scripts/sdk.py
selection=(--package assets --package gfx --gfx-adapter lit)
python3 "$sdk" kit.tar.gz --with-hosts
python3 "$sdk" kit.tar.gz --install sdk "${selection[@]}"
python3 "$sdk" kit.tar.gz --audit sdk "${selection[@]}" > before.json
mkdir -p examples/assets/paint web target/assets/tangent
cp "$root"/examples/assets/paint/{paint.blood,draw.c,paint.js,run.sh,reference.py,check.py,samples.sha256} examples/assets/paint/
# Keep the fixture's directory conventions without accessing checkout hosts.
ln -s sdk/backends backends
ln -s sdk/vendor vendor
cat >examples/assets/paint/package.blood <<'BLOOD'
Package {
    name:"texture_bridge"
    deps:[Dep {name:"gfx"}, Dep {name:"assets"}, Dep {name:"bloodshot"}]
    ffi:Ffi {symbols:["paint_plan","inspect_emission"]}
}
BLOOD
python3 - <<'PY'
import json
from pathlib import Path
kit=json.loads(Path("before.json").read_text())
assert set(kit["packages"])=={"gfx","assets","bloodshot"}
assert kit["gfx_adapters"]==["lit"]
members=["examples/assets/paint"]+["sdk/"+p["path"] for p in kit["packages"].values()]
Path("workspace.blood").write_text('Workspace {toolchain:"'+kit["toolchain"]+'",members:'+json.dumps(members)+'}\n')
PY
cat >build.sh <<'BUILD'
#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
: "${WGPU_HOME:?Set WGPU_HOME to the wgpu-native 29.0.1.1 Linux prefix}"
export LD_LIBRARY_PATH="$WGPU_HOME/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
if [[ -z ${VK_ICD_FILENAMES:-} && -z ${VK_DRIVER_FILES:-} && -f /usr/lib/chromium/vk_swiftshader_icd.json ]]; then
    export VK_ICD_FILENAMES=/usr/lib/chromium/vk_swiftshader_icd.json
fi
(cd sdk && sha256sum --quiet -c SHA256SUMS)
blood check
blood build texture_bridge --emit cdylib --emit-header reader.h -o libreader.so
blood build texture_bridge --target wasm32-unknown-unknown --emit cdylib -o web/reader.wasm
# Retry transient HTTP failures while retaining the upstream size and hash checks.
curl() { command curl --retry 3 --retry-max-time 45 "$@"; }
(source examples/assets/paint/run.sh "$PWD" "$WGPU_HOME")
# Cache only files that passed the sample hash checks for later offline edits.
while read -r digest file; do
    cp -- "$file" target/assets/tangent/
done < examples/assets/paint/samples.sha256
BUILD
chmod +x build.sh
timeout 360s ./build.sh
python3 "$sdk" kit.tar.gz --audit sdk "${selection[@]}" > after.json
cmp before.json after.json
printf 'Verified %s/target/materials.png\n' "$out"
