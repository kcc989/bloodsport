#!/bin/sh
set -eu
cd "$(dirname "$0")/../.."
blood=${BLOOD:-$PWD/.tools/blood/blood}
examples/nav-web/build-crowd.sh
out=$PWD/target/nav-viewer
mkdir -p "$out"
cp target/group.wasm target/avoid.wasm "$out/"
cp backends/nav-web/*.blood backends/nav-web/*.mjs backends/nav-web/*.json backends/nav-web/prepare-generator.py "$out/"
cp examples/nav-web/index.html examples/nav-web/viewer.mjs "$out/"
python3 - <<'PY'
import ctypes as c
from pathlib import Path
build = c.CDLL("target/steering.so").bs_nav_recipe
build.argtypes = [c.c_uint32,c.c_void_p,c.c_size_t]
buf = (c.c_uint8*512)()
size = build(2,buf,len(buf))
assert size == 376
Path("target/nav-viewer/court.bsn").write_bytes(bytes(buf[:size]))
PY
cd "$out"
"$blood" check
"$blood" build nav_web --target wasm32-unknown-unknown --emit cdylib -o nav.wasm
npm ci --ignore-scripts --no-audit --no-fund
python3 prepare-generator.py
echo "Serve target/nav-viewer on loopback and open index.html"
