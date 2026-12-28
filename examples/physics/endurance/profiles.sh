#!/usr/bin/env bash
# Separate processes isolate the native allocator and WASM memory samples.
set -euo pipefail
cd "$(dirname "$0")"
for profile in default two eight arms stacks filtered park awake; do
  echo "=== $profile ==="
  python3 -u measure.py --profile "$profile" --ticks 320 "$@"
done
# Compare measured responses on each host. These equivalences depend on this rig.
python3 - "$@" <<'PY'
import struct
import sys
from pathlib import Path

folder=Path("../../../backends/physics-rapier/target/endurance")
for host in (["native","browser"] if "--web" in sys.argv else ["native"]):
    def read(name):
        return list(struct.iter_unpack("<6I2fIfIfI",(folder/f"{host}-{name}.bin").read_bytes()))
    default,eight,arms,stacks,filtered=map(read,("default","eight","arms","stacks","filtered"))
    assert all(len(rows)==320 for rows in (default,eight,arms,stacks,filtered))
    for d,e,a,s,f in zip(default,eight,arms,stacks,filtered):
        # Stack height, peak neighbor penetration and overlapping pair count.
        for i in (6,9,10):
            assert a[i]==f[i]==d[i] and s[i]==e[i]
        # First hinge angle and worst anchor error.
        for i in (7,11):
            assert s[i]==f[i]==d[i] and a[i]==e[i]
    assert any(d[6]!=e[6] and d[7]!=e[7] for d,e in zip(default,eight))
    print(host,"local overrides reproduced corresponding stack and hinge samples")
PY
