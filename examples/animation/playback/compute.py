"""Optional native wgpu compute parity with the installed lit shader."""
import ctypes as c
from pathlib import Path
import struct
import numpy as np
import wgpu


def native_compute(lib, raw):
    span = [c.c_void_p,c.c_size_t]
    lib.rig_morph.argtypes = span+[c.c_uint]+span*6
    lib.rig_morph.restype = c.c_uint
    n = 3716
    bind, offsets = (c.c_byte*(n*48))(), (c.c_float*(n*25))()
    counts = (c.c_uint*4)()
    assert lib.rig_morph(raw,len(raw),50,bind,n,(c.c_byte*(120*41*48))(),120*41,
                         (c.c_uint*12450)(),12450,counts,4,offsets,n*25,(c.c_float*240)(),240)
    assert list(counts[:3]) == [n,12444,41]
    adapter = wgpu.gpu.request_adapter_sync()
    print("native compute",adapter.info["device"],flush=True)
    device = adapter.request_device_sync()
    module = device.create_shader_module(code=Path("web/lit.wgsl").read_text())
    pipeline = device.create_compute_pipeline(layout="auto",compute=dict(module=module,entry_point="morph_skin"))
    flags = wgpu.BufferUsage
    def storage(data):
        return device.create_buffer_with_data(data=bytes(data),usage=flags.STORAGE)
    rows, deltas = storage(bind), storage(offsets)
    def check(count,joints,weights,cpu):
        view = bytearray(3232)
        struct.pack_into("<f4I",view,92,2.0,n,count,0,41)
        buffers = {
            0: device.create_buffer_with_data(data=view,usage=flags.UNIFORM),
            3: rows, 4: storage(joints),
            5: device.create_buffer(size=count*n*48,usage=flags.STORAGE|flags.COPY_SRC),
            8: deltas, 9: storage(weights)
        }
        group = device.create_bind_group(layout=pipeline.get_bind_group_layout(0),
            entries=[dict(binding=i,resource=dict(buffer=b)) for i,b in buffers.items()])
        encoder = device.create_command_encoder()
        compute = encoder.begin_compute_pass()
        compute.set_pipeline(pipeline)
        compute.set_bind_group(0,group)
        compute.dispatch_workgroups((count*n+63)//64)
        compute.end()
        device.queue.submit([encoder.finish()])
        out = np.frombuffer(device.queue.read_buffer(buffers[5]),dtype="<f4")
        expected = np.ctypeslib.as_array(cpu)
        split = count*n*4
        assert np.array_equal(out[3:split:4].view("u4"),expected[3:split:4].view("u4"))
        assert np.array_equal(out[split+7::8],expected[split+7::8])
        peak = np.abs(out-expected).max()
        assert peak < 1e-4,peak
        print("native compute peak",count,peak,flush=True)
        for i in (0,4,5,9):
            buffers[i].destroy()
    return check,device.destroy
