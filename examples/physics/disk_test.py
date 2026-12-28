"""Run a fresh writer and reader per target. Keep all generated files temporary."""
import ctypes as c
from pathlib import Path
import subprocess
import sys
import tempfile


def native(lib, path, mode):
    app = c.CDLL(str(lib.resolve()))
    trace = (c.c_uint32 * 1200)()
    buf = (c.c_uint8 * (1024 * 1024))()
    for fn in (app.snapshot_write, app.snapshot_read):
        fn.argtypes = [c.c_void_p, c.c_size_t, c.c_void_p, c.c_size_t]
        fn.restype = c.c_uint32
    if mode == 'write':
        n = app.snapshot_write(buf, len(buf), trace, len(trace))
        if not 0 < n <= len(buf):
            raise ValueError("save failed")
        path.write_bytes(bytes(buf[:n]))
        path.with_suffix('.trace').write_bytes(bytes(trace))
    else:
        data = path.read_bytes()
        buf[:len(data)] = data
        if mode == "reject":
            if app.snapshot_read(buf, len(data), trace, len(trace)):
                raise ValueError("accepted foreign target")
            return
        if not app.snapshot_read(buf, len(data), trace, len(trace)):
            raise ValueError("load failed")
        if bytes(trace) != path.with_suffix('.trace').read_bytes():
            raise ValueError("different continuation")
        for i in (0, 45, len(data) // 2, len(data) - 1):
            buf[i] ^= 1
            if app.snapshot_read(buf, len(data), trace, len(trace)):
                raise ValueError("accepted corruption")
            buf[i] ^= 1
        for size in (0, len(data) - 1, len(data) + 1):
            if app.snapshot_read(buf, size, trace, len(trace)):
                raise ValueError("accepted invalid length")


if __name__ == '__main__':
    artifact = Path(sys.argv[1])
    if len(sys.argv) == 4:
        native(artifact, Path(sys.argv[2]), sys.argv[3])
    else:
        wasm = artifact.is_dir()
        command = ['node', Path(__file__).with_name('disk_test.mjs')] if wasm else [sys.executable, __file__]
        with tempfile.TemporaryDirectory() as directory:
            file = Path(directory) / 'save.bin'
            for mode in ('write', 'read'):
                subprocess.run([*command, artifact, file, mode], check=True)
            print('WASM' if wasm else 'native', file.stat().st_size, 'bytes, 240 identical continuation steps in new process')
