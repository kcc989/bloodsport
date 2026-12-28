#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
kit="$dir/sdk.tar.gz"
selection=(--package physics --package bloodsport.nav)
python3 scripts/sdk.py --with-hosts "$kit"
python3 scripts/sdk.py --install "$dir/sdk" "${selection[@]}" "$kit"
python3 scripts/sdk.py --audit "$dir/sdk" "${selection[@]}" "$kit"
cp examples/physics/regions/*.{blood.in,py,mjs,c} "$dir/"
cd "$dir"
export CARGO_TARGET_DIR="$dir/target"
manifest=sdk/backends/physics-rapier/Cargo.toml
cargo build --release --locked --manifest-path "$manifest"
mkdir -p sdk/packages/physics/native app
cp target/release/libbloodsport_rapier.a sdk/packages/physics/native/
cat main.blood.in live.blood.in >app/main.blood
cp navigation.blood.in app/navigation.blood
echo 'Workspace { members: ["app","sdk/packages/physics","sdk/packages/nav","sdk/packages/bnav"] }' >workspace.blood
configure() {
    cat >app/package.blood <<PKG
Package {
    name: "regions"
    deps: [
        Dep {name:"physics",source:.Path {path:"../sdk/packages/physics"},allow_ffi:true},
        Dep {name:"bloodsport.nav",source:.Path {path:"../sdk/packages/nav"}}
    ]
    ffi: Ffi { symbols:["region_*","floor_recipe"], $1 }
}
PKG
    blood check
}
configure ''
blood build regions --emit cdylib --emit-header regions.h -o regions.so
if [[ " $* " == *" --memory "* ]]; then
    gcc -O2 -Wall -Wextra -Werror memory.c ./regions.so -o control
    gcc -O2 -Wall -Wextra -Werror -DLEAK_CHECK -fsanitize=leak memory.c ./regions.so -o leak
fi
if [[ " $* " == *" --web "* ]]; then
    cargo build --release --locked --manifest-path "$manifest" --target wasm32-unknown-unknown
    cp target/wasm32-unknown-unknown/release/bloodsport_rapier.wasm solver.wasm
    configure 'common: Link { ld_flags:["--allow-undefined","--export-memory"] }'
    blood build regions --target wasm32-unknown-unknown --emit cdylib -o regions.wasm
fi
python3 check.py "$@"
