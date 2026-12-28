"""Compare independent traces. A matching fixture is not a portability guarantee."""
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
    a, b = [struct.unpack('<720I', p.with_suffix('.trace').read_bytes()) for p in (native, wasm)]
    for i, name in enumerate(['position.y', 'velocity.y', 'event count']):
        diff = [j for j in range(240) if a[j*3+i] != b[j*3+i]]
        print(f'native/WASM {name}: {len(diff)} of 240 different, first index {diff[:1]}')
    subprocess.run([sys.executable, here/'disk_test.py', sys.argv[1], wasm, 'reject'], check=True)
    subprocess.run(['node', here/'disk_test.mjs', sys.argv[2], native, 'reject'], check=True)
    print('Both runtimes rejected the other target’s disk save')
