#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
root=$PWD
sdk=$(cd "${FIELD_SDK:-$root}" && pwd)
wgpu=$(realpath "${WGPU_HOME:?Use the prefix from scripts/bgpu.sh}")
cd target/field
export LD_LIBRARY_PATH="$PWD:$wgpu/lib${LD_LIBRARY_PATH:+:$LD_LIBRARY_PATH}"
apps=(native tiles graph press canopy aperture silk orbit glow ink pond span transit vesper helios)
if [[ ${1:-} == --helios ]]; then apps=(helios); fi
if [[ ${1:-} == --vesper ]]; then apps=(vesper); fi
if [[ ${1:-} == --transit ]]; then apps=(transit); fi
if [[ ${1:-} == --span ]]; then apps=(span); fi
if [[ ${1:-} == --pond ]]; then apps=(pond); fi
if [[ ${1:-} == --ink ]]; then apps=(ink); fi
if [[ ${1:-} == --glow ]]; then apps=(glow); fi
if [[ ${1:-} == --orbit ]]; then apps=(orbit); fi
if [[ ${1:-} == --measure-aperture ]]; then apps=(aperture); fi
extra=()
args=()
if [[ ${1:-} == --canopy || ${1:-} == --aperture || ${1:-} == --silk ]]; then args=("$1"); fi
if [[ ${1:-} == --window || ${#args[@]} -gt 0 ]]; then
  platform=$sdk/backends/platform-native
  apps=(window)
  extra=(-I"$platform" "$platform/window.c" -lSDL2)
fi
for app in "${apps[@]}"; do
  clang -std=c23 -O2 -Wall --embed-dir="$sdk/packages/gfx" --embed-dir="$root/examples/draw/field" -I. -I"$wgpu/include" \
  -I"$sdk/vendor/bloodshot/src/linux" -I"$sdk/backends/gfx-wgpu" \
  "$root/examples/draw/field/$app.c" "${extra[@]}" -L. -lfield -L"$wgpu/lib" -lwgpu_native -o "$app"
  "./$app" "${args[@]}"
  if [[ $app == transit ]]; then ./transit flight; fi
done
