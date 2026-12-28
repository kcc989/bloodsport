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
program=native
apps=(native tiles graph press canopy aperture silk orbit glow ink pond span transit flight vesper helios)
case "$mode" in
  '') ;;
  --build) apps=() ;;
  --transit) apps=(transit flight) ;;
  --measure-aperture) apps=(aperture) ;;
  --window) program=window apps=(graph) ;;
  --canopy|--aperture|--silk) program=window apps=("${mode#--}") ;;
  *)
    [[ " ${apps[*]} " == *" ${mode#--} "* ]] || { echo "Unknown demo $mode" >&2; exit 2; }
    apps=("${mode#--}") ;;
esac
export PATH="$root/.tools/blood:$PATH"
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/field"
cp "$demo"/*.blood "$stage/field/"
rm "$stage/field/exports.blood"
cp -R "$demo/$program" "$stage/field/$program"
mv "$stage/field/$program/package.blood" "$stage/field/"
packages=("$sdk/packages/gfx" "$stage/field")
if [[ $program == window ]]; then
  cp "$demo/native/kit.blood" "$stage/field/"
  packages+=("$sdk"/packages/{input,platform} "$sdk"/backends/{platform-native,gfx-window})
fi
bash "$sdk/backends/gfx-native/build.sh" "$out/field-$program" field.main "${packages[@]}"
cd "$out"
if [[ $program == window ]]; then exec "./field-window" "${apps[0]}" "$demo" "$sdk/packages/gfx"; fi
for app in ${apps[@]+"${apps[@]}"}; do ./field-native "$app" "$demo" "$sdk/packages/gfx"; done
