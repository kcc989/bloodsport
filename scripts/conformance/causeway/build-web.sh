#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
(cd sdk && sha256sum --quiet -c SHA256SUMS)
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
mkdir -p "$stage/app" web
cp -R sdk workspace.blood "$stage/"
cp "$stage/sdk/packages/nav/package.web" "$stage/sdk/packages/nav/package.blood"
cp browser.blood.in "$stage/app/browser.blood"
sed 's/bloodsport.nav.Detour/nav_web.Browser/g' app/main.blood > "$stage/app/main.blood"
sed -e 's/deps:\[/deps:[Dep {name:"nav_web",allow_ffi:true},/' \
    -e 's/symbols:\["crossing","send","recv","usleep"\]/symbols:["crossing","trip_*"], common:Link {ld_flags:["--allow-undefined","--export-memory"]}/' \
    app/package.blood > "$stage/app/package.blood"
(cd "$stage" && blood check && blood build causeway --target wasm32-unknown-unknown --emit cdylib -o trip.wasm)
cp "$stage/trip.wasm" web/
target=$(realpath -m "${CARGO_TARGET_DIR:-$PWD/cargo}")
cargo build --manifest-path sdk/backends/physics-rapier/Cargo.toml --target-dir "$target" --target wasm32-unknown-unknown --locked --release
cp "$target/wasm32-unknown-unknown/release/bloodsport_rapier.wasm" web/solver.wasm
cp sdk/backends/nav-web/{host.mjs,recipe.mjs,prepare-generator.py,package*.json} web/
cp trip.mjs web/
(cd web && npm ci --ignore-scripts --no-audit --no-fund && python3 prepare-generator.py)
