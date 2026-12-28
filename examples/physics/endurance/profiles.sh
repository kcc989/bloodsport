#!/usr/bin/env bash
# Separate processes isolate the native allocator and WASM memory samples.
set -euo pipefail
cd "$(dirname "$0")"
for profile in default two eight filtered park awake; do
  echo "=== $profile ==="
  python3 -u measure.py --profile "$profile" --ticks 320 "$@"
done
# Sensors that see nothing must not change the motion, and more iterations must.
python3 - "$@" <<'PY'
import struct
import sys
from pathlib import Path

folder=Path("../../../target/physics/endurance")
for host in (["native","browser"] if "--web" in sys.argv else ["native"]):
    def read(name):
        return list(struct.iter_unpack("<6I2fIfIfI",(folder/f"{host}-{name}.bin").read_bytes()))
    default,eight,filtered=map(read,("default","eight","filtered"))
    assert all(len(rows)==320 for rows in (default,eight,filtered))
    # Stack height, hinge angle, peak penetration, overlaps and anchor error.
    for d,f in zip(default,filtered):
        assert all(f[i]==d[i] for i in (6,7,9,10,11))
    assert any(d[6]!=e[6] and d[7]!=e[7] for d,e in zip(default,eight))
    print(host,"sensor filters kept the stack and hinge samples")
PY
