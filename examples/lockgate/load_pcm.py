from array import array

def prepare(folder):
    # Spatial gravel from the native Blood demo, single-frame clicks around
    # the jobs and a unique nonzero sequence number on the second channel.
    pcm=array("f",(folder/"scripted.pcm").read_bytes()[:144000*8])
    assert len(pcm)==288000 and any(pcm[::2])
    for i in range(144000):
        pcm[2*i+1]=(i+1)/1048576
        if i%28800 in (16*960-1,17*960,20*960):
            pcm[2*i]=.875
    (folder/"load.pcm").write_bytes(pcm.tobytes())
    return pcm
