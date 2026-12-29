#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../../.."
dir=$(mktemp -d)
trap 'rm -rf -- "$dir"' EXIT
kit="$dir/sdk.tar.gz"
selection=(--package physics --package bloodsport.nav)
tools/cli/bloodsport kit --with-hosts "$kit"
tools/cli/bloodsport kit --install "$dir/sdk" "${selection[@]}" "$kit"
tools/cli/bloodsport kit --audit "$dir/sdk" "${selection[@]}" "$kit"
cp examples/physics/regions/*.{blood.in,py,mjs,c} "$dir/"
cd "$dir"
mkdir -p app
cat main.blood.in live.blood.in >app/main.blood
cp navigation.blood.in app/navigation.blood
echo 'Workspace { members: ["app","sdk/packages/bbox3d","sdk/packages/physics","sdk/packages/nav","sdk/packages/bnav"] }' >workspace.blood
cat >app/package.blood <<PKG
Package {
    name: "regions"
    caps: [.Scheduler]
    deps: [
        Dep {name:"physics",source:.Path {path:"../sdk/packages/physics"},caps:[.Scheduler]},
        Dep {name:"bloodsport.nav",source:.Path {path:"../sdk/packages/nav"}}
    ]
    ffi: Ffi { symbols:["region_*","floor_recipe"] }
}
PKG
blood check
blood build regions --emit cdylib --emit-header regions.h -o regions.so
if [[ " $* " == *" --memory "* ]]; then
    gcc -O2 -Wall -Wextra -Werror memory.c ./regions.so -o control
    gcc -O2 -Wall -Wextra -Werror -DLEAK_CHECK -fsanitize=leak memory.c ./regions.so -o leak
fi
if [[ " $* " == *" --web "* ]]; then
    blood build regions --target wasm32-unknown-unknown --emit cdylib -o regions.wasm
fi
python3 check.py "$@"
