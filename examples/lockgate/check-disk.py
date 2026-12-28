"""The SDL disk driver can add complete silent quanta at start and end."""
from pathlib import Path

folder=Path(__file__).resolve().parents[2]/"target/lockgate"
disk=(folder/"live.raw").read_bytes()
expected=(folder/"scripted.pcm").read_bytes()
assert len(expected)==960000*8
offset=disk.find(expected)
assert offset>=0 and offset%4096==0,"SDL capture has a gap or changed samples"
assert not any(disk[:offset]) and not any(disk[offset+len(expected):])
print("SDL disk matched 960000 stereo frames at frame",offset//8)
