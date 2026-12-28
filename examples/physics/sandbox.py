"""Interactive terminal host for the same live Blood simulation as sandbox.html."""
import ctypes as c
import math
from pathlib import Path
import sys

root = Path(__file__).resolve().parents[2] / 'backends/physics-rapier/target/sandbox'
lib = c.CDLL(str(root/'drop.so'))
lib.sandbox_open.argtypes = [c.c_void_p,c.c_size_t]
lib.sandbox_open.restype = c.c_uint32
lib.sandbox_control.argtypes = [c.c_uint32]*3 + [c.c_float]*3
lib.sandbox_joint.argtypes = [c.c_uint32,c.c_uint32,c.c_void_p,c.c_size_t]
lib.sandbox_loads.argtypes = lib.sandbox_joint.argtypes
lib.sandbox_lines.argtypes = [c.c_uint32,c.c_void_p,c.c_size_t]
vertices = (c.c_float * (8192*6))()


def command(w,op,index=0,x=0,y=0,z=0):
    return lib.sandbox_control(w,op,index,x,y,z)


def load(path):
    with path.open('rb') as file:
        data = file.read(1048577)
    w = lib.sandbox_open(data,len(data))
    if not w:
        raise ValueError("invalid graph or sandbox budget exceeded")
    return w


def inspect(w,index):
    row = (c.c_float*8)()
    kind = lib.sandbox_joint(w,index,row,8) if 0<=index<256 else 0
    if not kind:
        raise ValueError('invalid joint')
    first,second,q,limited,lo,hi,mode,target = row
    parts = [['','Fixed','Spherical','Hinge','Slider','Spring','Rope'][kind],f'bodies {int(first)} to {int(second)}']
    if kind in (5,6):
        parts.extend([f'{q:.3f} m', ('rest' if kind==5 else 'maximum') + f' {lo:.3f} m'])
    elif kind>=3:
        unit = 'rad' if kind==3 else 'm'
        parts.append(f'{q:.3f} {unit}')
        parts.append(f'limits {lo:.2f} to {hi:.2f} {unit}' if limited else 'no limits')
        parts.append('motor off' if not mode else
                     f'speed {target:.2f} {unit}/s' if mode==1 else f'position {target:.2f} {unit}')
    print(' · '.join(parts))


def draw(w):
    n = lib.sandbox_lines(w,vertices,len(vertices))
    if n <= 0:
        raise ValueError("no visible lines or 8192 segment limit exceeded")
    v = vertices[:n*6]
    points = [(x+.3*z,y+.16*z) for x,y,z in zip(v[::3],v[1::3],v[2::3])]
    if not all(math.isfinite(x+y) for x,y in points):
        raise ValueError("nonfinite output")
    xs, ys = zip(*points)
    scale = min(72/max(max(xs)-min(xs),.001),36/max(max(ys)-min(ys),.001))
    grid = [[' ']*78 for _ in range(21)]
    for (x,y),(a,b) in zip(points[::2],points[1::2]):
        count = max(1,int(math.hypot(x-a,y-b)*scale*2))
        for i in range(count+1):
            col = round(2+(x-min(xs)+(a-x)*i/count)*scale)
            row = round(1+(max(ys)-y+(y-b)*i/count)*scale/2)
            grid[row][col] = '•'
    print('\n'.join(''.join(row) for row in grid))


def main():
    path = Path(sys.argv[1]) if len(sys.argv)>1 else root/'pendulum.bpsc'
    w = load(path)
    try:
        draw(w)
        print('force BODY X DY | torque BODY Z | clear BODY | loads BODY')
        print('step N | push BODY X Y Z | motor JOINT SPEED | off JOINT | inspect JOINT | reset | quit')
        for line in sys.stdin:
            args = line.split()
            if not args:
                continue
            try:
                op = args[0]
                if op == 'quit':
                    break
                if op == 'loads' and len(args)==2:
                    index = int(args[1])
                    row = (c.c_float*3)()
                    if not 0<=index<256 or not lib.sandbox_loads(w,index,row,3):
                        raise ValueError('choose a dynamic body')
                    print(f'Force X {row[0]:.3f} N · Torque Z {row[1]:.3f} N·m · Spin Z {row[2]:.3f} rad/s')
                    continue
                if op == 'inspect'  and len(args)==2:
                    inspect(w,int(args[1]))
                    continue
                if op == 'reset':
                    new = load(path)
                    command(w,0)
                    w = new
                elif op == 'step' and len(args)==2 and 1<=int(args[1])<=600:
                    for _ in range(int(args[1])):
                        if not command(w,1):
                            raise ValueError('step failed')
                elif op in ('push','motor','off','force','torque','clear') and len(args)=={'push':5,'motor':3,'off':2,'force':4,'torque':3,'clear':2}[op]:
                    index = int(args[1])
                    values = list(map(float,args[2:]))
                    if op == 'motor':
                        values.extend([60,20])
                    if not 0<=index<256 or not command(w,{'push':2,'motor':3,'off':4,'force':5,'torque':6,'clear':7}[op],index,*values):
                        raise ValueError('invalid target or operation')
                else:
                    raise ValueError('invalid command')
                draw(w)
            except (ValueError,OverflowError) as error:
                if not sys.stdin.isatty():
                    raise
                print(error,file=sys.stderr)
    finally:
        command(w,0)


if __name__ == '__main__':
    main()
