#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
python3 packages/gfx/extract_particles.py | cmp - packages/gfx/particles.blood
demo=examples/draw/field
out=$root/target/field
export PATH="$root/.tools/blood:$PATH"
mkdir -p "$out/web"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
cp -R packages/gfx "$stage/"
mkdir "$stage/field"
cp "$demo"/*.blood "$stage/field/"
echo 'Workspace {toolchain:"0.0.25",members:["gfx","field"]}' >"$stage/workspace.blood"
(cd "$stage" && blood check && blood test &&
 blood build field --target wasm32-unknown-unknown --emit cdylib -o "$out/web/field.wasm" &&
 blood build field --emit cdylib --emit-header "$out/field.h" -o "$out/libfield.so")
cp "$demo"/{*.wgsl,index.html,app.js,tiles.html,tiles.js,graph.html,graph.js,press.html,press.js,canopy.html,canopy.js,aperture.html,aperture.js,silk.html,silk.js,orbit.js,orbit.html,glow.html,glow.js,ink.js,ink.html,pond.js,pond.html,span.js,span.html,transit.js,transit.html,vesper.js,vesper.html,helios.js,helios.html} packages/gfx/{shadow,particles,decal,outline,selection,edge_aa,particle_soft,particle_step,particle_project,particle_order,motion,temporal,bloom*}.wgsl backends/gfx-web/{commands,readback}.js "$out/web/"
