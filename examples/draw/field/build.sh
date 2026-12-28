#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
sdk=$(cd "${FIELD_SDK:-$root}" && pwd)
if [[ -n ${FIELD_SDK:-} ]]; then
  test -f "$sdk/sdk.lock.json"
  (cd "$sdk" && shasum -a 256 -c SHA256SUMS >/dev/null)
  for file in packages/gfx/extract_particles.py backends/gfx-web/{commands,readback}.js backends/gfx-wgpu/{commands,capture}.h; do
    test -f "$sdk/$file" || { echo "Missing $file. Install gfx with the commands and shaders adapters." >&2; exit 1; }
  done
fi
python3 "$sdk/packages/gfx/extract_particles.py" | cmp - "$sdk/packages/gfx/particles.blood"
demo=examples/draw/field
out=$root/target/field
export PATH="$root/.tools/blood:$PATH"
mkdir -p "$out/web"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R "$sdk/packages/gfx" "$stage/"
mkdir "$stage/field"
cp "$demo"/*.blood "$stage/field/"
echo 'Workspace {toolchain:"0.0.25",members:["gfx","field"]}' >"$stage/workspace.blood"
(cd "$stage" && blood check && blood test &&
 blood build field --target wasm32-unknown-unknown --emit cdylib -o "$out/web/field.wasm" &&
 blood build field --emit cdylib --emit-header "$out/field.h" -o "$out/libfield.so")
cp "$demo"/{*.wgsl,index.html,app.js,tiles.html,tiles.js,graph.html,graph.js,press.html,press.js,canopy.html,canopy.js,aperture.html,aperture.js,silk.html,silk.js,orbit.js,orbit.html,glow.html,glow.js,ink.js,ink.html,pond.js,pond.html,span.js,span.html,transit.js,transit.html,vesper.js,vesper.html,helios.js,helios.html} "$sdk/packages/gfx"/*.wgsl "$sdk/backends/gfx-web"/{commands,readback}.js "$out/web/"
