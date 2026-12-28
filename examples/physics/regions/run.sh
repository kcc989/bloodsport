#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
kit="$dir/sdk.tar.gz"
selection=(--package physics --package bloodsport.nav --package nav_web)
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
sh sdk/packages/nav/build.sh
configure() {
    local services=bloodsport.nav.Detour members= dep=
    if [[ $1 == web ]]; then
        services="Tiles, nav_web.Browser"
        cp sdk/packages/nav/package.web sdk/packages/nav/package.blood
        members=',"sdk/packages/nav"'
        dep='Dep {name:"bloodsport.nav",source:.Path {path:"../sdk/packages/nav"},allow_ffi:true},'
    fi
    sed "s/NAV_SERVICES/$services/g" main.blood.in live.blood.in >app/main.blood
    cp "$1.blood.in" app/navigation.blood
    echo "Workspace { members: [\"app\",\"sdk/packages/physics\",\"sdk/$2\"$members] }" >workspace.blood
    cat >app/package.blood <<PKG
Package {
    name: "regions"
    deps: [
        Dep {name:"physics",source:.Path {path:"../sdk/packages/physics"},allow_ffi:true},
        $dep
        Dep {name:"$3",source:.Path {path:"../sdk/$2"},allow_ffi:true}
    ]
    ffi: Ffi { symbols:["region_*","floor_recipe"], $4 }
}
PKG
    blood check
}
configure native packages/nav bloodsport.nav ''
blood build regions --emit cdylib --emit-header regions.h -o regions.so
if [[ " $* " == *" --memory "* ]]; then
    gcc -O2 -Wall -Wextra -Werror memory.c ./regions.so -o control
    gcc -O2 -Wall -Wextra -Werror -DLEAK_CHECK -fsanitize=leak memory.c ./regions.so -o leak
fi
if [[ " $* " == *" --web "* ]]; then
    cargo build --release --locked --manifest-path "$manifest" --target wasm32-unknown-unknown
    cp target/wasm32-unknown-unknown/release/bloodsport_rapier.wasm solver.wasm
    configure web backends/nav-web nav_web 'common: Link { ld_flags:["--allow-undefined","--export-memory"] }'
    blood build regions --target wasm32-unknown-unknown --emit cdylib -o regions.wasm
    cp sdk/backends/nav-web/{host.mjs,recipe.mjs,prepare-generator.py,package*.json} .
    npm ci --ignore-scripts --no-audit --no-fund
    python3 prepare-generator.py
fi
python3 check.py "$@"
