"""Compare independent traces and continue each save on the other target."""
from pathlib import Path
import struct
import subprocess
import sys
import tempfile

here = Path(__file__).parent
with tempfile.TemporaryDirectory() as temp:
    native = Path(temp) / 'native'
    wasm = Path(temp) / 'wasm'
    subprocess.run([sys.executable, here/'disk_test.py', sys.argv[1], native, 'write'], check=True)
    subprocess.run(['node', here/'disk_test.mjs', sys.argv[2], wasm, 'write'], check=True)
    a, b = [struct.unpack('<1200I', p.with_suffix('.trace').read_bytes()) for p in (native, wasm)]
    for i, name in enumerate(['position.y', 'velocity.y', 'event count', 'loaded velocity.x', 'loaded angular.z']):
        diff = [j for j in range(240) if a[j*5+i] != b[j*5+i]]
        assert not diff, (name, len(diff), diff[0])
    subprocess.run([sys.executable, here/'disk_test.py', sys.argv[1], wasm, 'read'], check=True)
    subprocess.run(['node', here/'disk_test.mjs', sys.argv[2], native, 'read'], check=True)
    print('Native and WASM give the same 240 steps, and each continues the save of the other')
