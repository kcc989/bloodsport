#!/usr/bin/env bash
# Build the pinned native graphics library from its Blood sources under .tools,
# and keep the sources that Blood programs use directly.
# bgpu keeps the C interface and library name of wgpu-native 29.0.1.1.
set -euo pipefail
cd "$(dirname "$0")/.."
root=$PWD
case "$(uname -sm)" in
    "Linux x86_64") library=libwgpu_native.so ;;
    "Darwin arm64") library=libwgpu_native.dylib ;;
    *) echo 'Expected Linux x86-64 or macOS on Apple silicon' >&2; exit 1 ;;
esac
version=v0.1.4
revision=b8861d39cbf95a7ef74e9306b3cf249878486115
digest=2d579ebc85cfaaeb0cbdae8d638070f6b114cd6b20fbc01de7bedb5364466ed5
prefix=$root/.tools/bgpu-$version
report() { printf 'export WGPU_HOME=%q\n' "$prefix"; }
if [[ -f $prefix/lib/$library && -d $prefix/packages && $(cat "$prefix/bgpu-revision" 2>/dev/null) == "$revision" ]]; then
    report
    exit 0
fi
[[ ! -e $prefix ]] || { echo "Unexpected or older files in $prefix. Move them away and run this again." >&2; exit 1; }
blood=${BLOOD:-$root/.tools/blood/blood}
[[ -x $blood ]] || { echo 'Run scripts/bootstrap.sh first' >&2; exit 1; }
blood=$(realpath "$blood")
stage=$(mktemp -d "$root/.tools/bgpu.XXXXXXXX")
trap 'rm -rf "$stage"' EXIT
mkdir -p "$stage/host/include/webgpu" "$stage/host/lib" "$stage/package"
# Only the C headers come from the release. The library is compiled here.
curl --retry 1 --connect-timeout 15 --max-time 120 -fsSL -o "$stage/package.zip" \
    "https://github.com/Joseluk/bgpu/releases/download/bgpu-native-$version/bgpu-native-linux-x86_64.zip"
echo "$digest  $stage/package.zip" | shasum -a 256 -c - >&2
unzip -q "$stage/package.zip" 'include/*' -d "$stage/package"
cp "$stage/package/include/webgpu/"{webgpu,wgpu}.h "$stage/host/include/webgpu/"
git init -q "$stage/source"
git -C "$stage/source" fetch -q --depth 1 https://github.com/Joseluk/bgpu "$revision"
git -C "$stage/source" -c advice.detachedHead=false checkout -q FETCH_HEAD
test "$(git -C "$stage/source" rev-parse HEAD)" = "$revision"
echo 'Compiling bgpu. This takes about two minutes.' >&2
(cd "$stage/source" && "$blood" build bgpu_native --emit cdylib --release -o "$stage/host/lib/$library") >&2
if [[ $library == *.dylib ]]; then
    # Programs find the library through their own run path.
    install_name_tool -id "@rpath/$library" "$stage/host/lib/$library"
    codesign --force --sign - "$stage/host/lib/$library"
fi
# Blood programs compile these packages into themselves.
mkdir "$stage/host/packages"
cp -R "$stage/source/pkg/"{bgpu,bgpu-core,bgpu-d3d12,bgpu-gl,bgpu-hal,bgpu-metal,bgpu-types,bgpu-vk,bnaga} "$stage/host/packages/"
cp "$stage/source/"{LICENSE,THIRD-PARTY-NOTICES.md} "$stage/host/"
echo "$revision" > "$stage/host/bgpu-revision"
mv "$stage/host" "$prefix"
report
