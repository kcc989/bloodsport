"""Cook four isolated tiles and provide an unpacked bilinear oracle."""
import ctypes as c
import numpy as np


def cook_tiles(atlas):
    cook = c.CDLL("./libreader.so").sample_tile
    cook.argtypes = [c.c_void_p,c.c_size_t]*4
    commands = np.zeros((7,8),np.uint32)
    levels = [np.full((2048>>i,2048>>i,4),[255,0,255,255],np.uint8) for i in range(5)]
    tiles = []
    for x,y,width,mode in [(0,0,1024,1),(1024,0,1024,0),(0,1024,1024,2),(1024,1024,512,1)]:
        info = np.array([2048,2048,x,y,width,width,0,mode],np.uint32)
        buf = np.empty(sum((width>>i)**2*4 for i in range(width.bit_length())),np.uint8)
        assert cook(info.ctypes.data,8,atlas.ctypes.data,atlas.size,buf.ctypes.data,buf.size,
                    commands.ctypes.data,7)==width.bit_length()
        offset = 0
        chain = []
        for i,level in enumerate(levels):
            w = width>>i
            plane = buf[offset:offset+w*w*4].reshape(w,w,4)
            if i:
                # Linear alpha and unit-length normal reduction, allowing UNORM rounding.
                alpha = chain[-1][:,:,3].reshape(w,2,w,2).mean(axis=(1,3))
                assert np.array_equal(plane[:,:,3],np.floor(alpha+.5))
                if mode==2:
                    lengths = np.linalg.norm(plane[:,:,:3]/127.5-1,axis=2)
                    assert np.max(abs(lengths-1))<.007
            chain.append(plane)
            level[y:y+w,x:x+w] = plane
            offset += plane.size
            x,y = x//2,y//2
        tiles.append(chain)
    return np.concatenate([a.ravel() for a in levels]),tiles


def sample(tile,u,v,srgb):
    # Periodic indexing on individual planes. No atlas coordinates.
    w = len(tile)
    x,y = u*w-.5,v*w-.5
    left,top = np.floor(x).astype(int),np.floor(y).astype(int)
    a,b = x-left,y-top
    result = np.zeros((len(u),4))
    for dx,wx in enumerate((1-a,a)):
        for dy,wy in enumerate((1-b,b)):
            tap = tile[(top+dy)%w,(left+dx)%w]/255
            if srgb:
                rgb = tap[:,:3]
                tap[:,:3] = np.where(rgb<=.04045,rgb/12.92,((rgb+.055)/1.055)**2.4)*tap[:,3:]
            result += tap*(wx*wy)[:,None]
    if srgb:
        result[:,:3] /= np.where(result[:,3:]>0,result[:,3:],1)
    return result
