"""Generate a portable fixture and native verdicts for differential browser tests."""
import ctypes as c
from pathlib import Path
import sys

lib = c.CDLL(str(Path(sys.argv[1]).resolve()))
out = Path(sys.argv[2])
for fn in (lib.table_bytes, lib.scene_valid):
    fn.argtypes = [c.c_void_p, c.c_size_t]
    fn.restype = c.c_uint32
data = (c.c_uint8 * 176)()
assert lib.table_bytes(data, 175) == 0
assert lib.table_bytes(data, len(data)) == len(data)
assert bytes(data[:4]) == b'BPSC' and lib.scene_valid(data, len(data)) == 1
(out / 'table.bpsc').write_bytes(data)
for size in range(len(data)):
    assert lib.scene_valid(data, size) == 0
verdicts = bytearray()
for i in range(len(data)):
    for bit in range(8):
        data[i] ^= 1 << bit
        verdicts.append(lib.scene_valid(data, len(data)))
        data[i] ^= 1 << bit
assert 0 < sum(verdicts) < len(verdicts)
(out / 'verdicts.bin').write_bytes(verdicts)
print(f'Native scene codec: {len(verdicts)} bit mutations, {sum(verdicts)} valid variants')
