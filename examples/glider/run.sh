#!/usr/bin/env bash
# Trusted local install. Never modify an existing project or start a persistent server.
set -euo pipefail
fail() { printf '%s\n' "$*" >&2; exit 1; }
if [[ ${1:-} == --help ]]; then
    echo 'Usage: examples/glider/run.sh NEW_DIRECTORY'
    echo 'Build and capture a standalone Linux and Chromium app. See examples/glider/README.md for prerequisites.'
    exit 0
fi
[[ $# == 1 && -n $1 ]] || fail 'Usage: examples/glider/run.sh NEW_DIRECTORY'
[[ ! -e $1 && ! -L $1 ]] || fail 'Choose a new project directory.'
project=$(realpath -m -- "$1")
root=$(cd "$(dirname "$0")/../.." && pwd -P)
[[ "$project/" != "$root/"* ]] || fail 'Choose a destination outside the SDK checkout.'
[[ $(uname -sm) == "Linux x86_64" ]] || fail 'This offscreen fixture requires Linux x86-64.'
[[ ! -d /usr/lib/llvm-19/bin ]] || export PATH="/usr/lib/llvm-19/bin:$PATH"
for tool in git python3 sha256sum cargo rustc clang timeout; do
    command -v "$tool" >/dev/null || fail "Missing $tool. See docs/VALIDATION.md."
done
python3 -c "from PIL import Image; from playwright.sync_api import sync_playwright" ||
    fail 'Install Pillow and Playwright in this Python environment. See docs/VALIDATION.md.'
export CHROMIUM=${CHROMIUM:-/usr/bin/chromium}
[[ -x $CHROMIUM ]] || fail 'Set CHROMIUM to the Chromium executable.'
CHROMIUM=$(realpath "$CHROMIUM")
[[ -d $(rustc --print target-libdir --target wasm32-unknown-unknown) ]] ||
    fail 'Install the Rust target with rustup target add wasm32-unknown-unknown.'
if [[ -z ${VK_ICD_FILENAMES:-} && -z ${VK_DRIVER_FILES:-} && -f /usr/lib/chromium/vk_swiftshader_icd.json ]]; then
    export VK_ICD_FILENAMES=/usr/lib/chromium/vk_swiftshader_icd.json
fi
if [[ -z ${WGPU_HOME:-} ]]; then
    WGPU_HOME="$root/.tools/wgpu-v29.0.1.1"
    if [[ ! -d $WGPU_HOME ]]; then "$root/scripts/wgpu.sh"; fi
fi
[[ -f "$WGPU_HOME/lib/libwgpu_native.so" && -d "$WGPU_HOME/include/webgpu" ]] ||
    fail 'Set WGPU_HOME to the extracted wgpu-native Linux prefix.'
WGPU_HOME=$(realpath "$WGPU_HOME")
export WGPU_HOME
if [[ ! -x "$root/.tools/blood/blood" ]]; then "$root/scripts/bootstrap.sh"; fi
export BLOOD="$root/.tools/blood/blood"
export PATH="$root/.tools/blood:$PATH"
cd "$root"
timeout 520s python3 scripts/conformance/build.py examples/glider "$project"
cd "$project"
timeout 120s blood test app
timeout 120s python3 check.py .
printf 'Verified Land and Relaunch. Open %s/report.json and the paired PNGs.\n' "$project"
printf 'To serve the viewer run python3 -m http.server 8000 --bind 127.0.0.1 --directory %q\n' "$project/web"
