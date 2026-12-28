#!/usr/bin/env bash
# Build the field demos as one native Blood program and run them, or the one that is named.
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
sdk=$(cd "${FIELD_SDK:-$root}" && pwd)
wgpu=$(realpath "${WGPU_HOME:?Use the prefix from scripts/bgpu.sh}")
demo=$root/examples/draw/field
out=$root/target/field
mode=${1:-}
case "$mode" in
  --window|--canopy|--aperture|--silk)
    # The window is still a C program.
    platform=$sdk/backends/platform-native
    args=()
    if [[ $mode != --window ]]; then args=("$mode"); fi
    cd "$out"
    export LD_LIBRARY_PATH="$PWD:$wgpu/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
    clang -std=c23 -O2 -Wall --embed-dir="$sdk/packages/gfx" --embed-dir="$demo" -I. -I"$wgpu/include" \
      -I"$sdk/vendor/bloodshot/src/linux" -I"$sdk/backends/gfx-wgpu" -I"$platform" \
      "$demo/window.c" "$platform/window.c" -lSDL2 -L. -lfield -L"$wgpu/lib" -lwgpu_native -o window
    exec ./window "${args[@]}" ;;
esac
apps=(native tiles graph press canopy aperture silk orbit glow ink pond span transit flight vesper helios)
case "$mode" in
  '') ;;
  --build) apps=() ;;
  --transit) apps=(transit flight) ;;
  --measure-aperture) apps=(aperture) ;;
  *)
    [[ " ${apps[*]} " == *" ${mode#--} "* ]] || { echo "Unknown demo $mode" >&2; exit 2; }
    apps=("${mode#--}") ;;
esac
export PATH="$root/.tools/blood:$PATH"
# Keep the folder between runs, so that Blood compiles only what changed.
stage=$out/native-stage
mkdir -p "$stage"
rm -rf "$stage"/{gfx,gfx-native,bgpu,field}
mkdir -p "$stage/field"
cp -R "$sdk/packages/gfx" "$sdk/backends/gfx-native" "$stage/"
cp -R "$wgpu/packages" "$stage/bgpu"
cp "$demo"/*.blood "$stage/field/"
rm "$stage/field/exports.blood"
cp -R "$demo/native" "$stage/field/native"
mv "$stage/field/native/package.blood" "$stage/field/"
echo 'Workspace {toolchain:"0.0.25",members:["gfx","gfx-native","field","bgpu/*"]}' >"$stage/workspace.blood"
(cd "$stage" && blood build field.main -o "$out/field-native") >&2
cd "$out"
for app in "${apps[@]}"; do ./field-native "$app" "$demo" "$sdk/packages/gfx"; done
