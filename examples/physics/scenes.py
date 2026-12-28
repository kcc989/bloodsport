"""Independent BPSC 2 examples. Run with an output directory."""
from pathlib import Path
from struct import pack
import sys


def node(key, motion, position, flags=0):
    return pack('<7I10f', key, motion, flags, 1, 1, 2, 2, 0.6, 0, 1, *position, 0, 0, 0, 1)


def terrain():
    header = pack('<4sII3f6I', b'BPSC', 2, 4, 0, -9.81, 0, 0, 6, 1, 2, 0, 1)
    mesh = pack('<3I12f6I', 4, 4, 2, -2,0,-2, -2,0,2, 2,0,2, 2,0,-2, 0,1,2, 0,2,3)
    field = pack('<3I9f', 5, 2, 3, 4,1,4, *([0.25]*6))
    return b''.join([header,
                     node(10,0,(-3,0,0)), mesh,
                     node(20,0,(3,0,0)), field,
                     node(30,1,(-3,2,0)), pack('<If', 0,0.3),
                     node(40,1,(3,2,0)), pack('<I3f', 1,0.2,0.2,0.2)])


def pendulum():
    # Fixed anchor with a separate massless sensor below the pivot.
    header = pack('<4sII3f6I', b'BPSC', 2, 3, 0,-9.81,0, 2, 8,1,2,0,1)
    anchor = node(1,0,(0,2,0),8) + pack('<I3f',1,.15,.15,.15)
    probe = pack('<7I10fI3f', 1, 10,1,1,1,2,2, .5,0,0, 0,-1.8,0, 0,0,0,1, 1,.25,.15,.2)
    def link(radius):
        bob = pack('<I4f',0,0,0,0,radius)
        rod = pack('<I10f',2,-.25,.25,0,.225,.025,.025,0,0,-.38268343,.92387953)
        return pack('<II',6,2) + bob + rod

    arm = node(2,1,(.5,1.5,0)) + link(.12)
    weight = node(3,1,(1,1,0)) + link(.17)
    def joint(key, a, b):
        return pack('<4I6f', key,a,b,1, 0,0,0, -.5,.5,0)
    return header + anchor + probe + arm + weight + joint(1,1,2) + joint(2,2,3)


if __name__ == "__main__":
    directory = Path(sys.argv[1])
    directory.mkdir(parents=True, exist_ok=True)
    (directory/"terrain.bpsc").write_bytes(terrain())
    (directory/"pendulum.bpsc").write_bytes(pendulum())
