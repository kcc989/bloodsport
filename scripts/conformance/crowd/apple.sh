#!/usr/bin/env bash
# Local, opt-in hardware run. Build dependencies are downloaded. Results stay local.
set -euo pipefail
cd "$(dirname "$0")/../../.."
if [[ $(uname -sm) != "Darwin arm64" ]]; then
    echo 'Requires Apple Silicon and a local macOS desktop' >&2
    exit 2
fi
: "${1:?Provide a new output directory}"
out=$1
mkdir -p "$(dirname "$out")"
mkdir "$out"
out=$(cd "$out" && pwd)
scripts/bootstrap.sh
export PATH="$PWD/.tools/blood:$PATH"
python3 -c 'import numpy, PIL, playwright.sync_api'
rustup target list --installed | grep -qx wasm32-unknown-unknown || {
    echo 'Install the WASM target with rustup target add wasm32-unknown-unknown' >&2
    exit 2
}
{
    sw_vers
    sysctl -n machdep.cpu.brand_string
    blood --version
    rustc --version
    python3 --version
    git rev-parse HEAD
} | tee "$out/environment.txt"
python3 scripts/conformance/crowd/build.py "$out/project"
python3 scripts/conformance/crowd/repeat.py "$out/project" "$out/cpu.json"
python3 scripts/conformance/crowd/run.py "$out/project" "$out/measurement" --apple --frames 600 --mode compare --quality "${2:-reference}"
