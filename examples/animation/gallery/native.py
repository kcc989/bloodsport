"""Optional offscreen native check with the installed WebGPU shader."""
import ctypes as c
from pathlib import Path
from struct import pack

import wgpu
from PIL import Image, ImageChops


def capture(lib, jobs, output):
    adapter = wgpu.gpu.request_adapter_sync()
    print("Native adapter", adapter.info["device"], flush=True)
    device = adapter.request_device_sync()
    queue = device.queue
    web = Path("web")
    module = device.create_shader_module(code=(web/"mesh.wgsl").read_text())
    pipeline = device.create_render_pipeline(
        layout="auto",
        vertex=dict(module=module, entry_point="mesh", buffers=[dict(array_stride=32, attributes=[
            dict(format=fmt, offset=offset, shader_location=i)
            for i, (fmt, offset) in enumerate([("float32x3", 0), ("float32x3", 12), ("float32x2", 24)])
        ])]),
        depth_stencil=dict(format="depth24plus", depth_write_enabled=True, depth_compare="less"),
        fragment=dict(module=module, entry_point="shade", targets=[dict(format="rgba8unorm")]))
    extent = (320, 600, 1)
    usage = wgpu.TextureUsage
    color = device.create_texture(size=extent, format="rgba8unorm", usage=usage.RENDER_ATTACHMENT | usage.COPY_SRC)
    depth = device.create_texture(size=extent, format="depth24plus", usage=usage.RENDER_ATTACHMENT)
    sheet = Image.new("RGB", (320*len(jobs), 1200))
    for job, item in enumerate(jobs):
        n, m = item["n"], item["m"]
        mesh, motion = [(web/f"{job}.{suffix}").read_bytes() for suffix in ("mesh", "motion")]
        ids = (c.c_uint*m)()
        key = lib.retain_clip(mesh, len(mesh), motion, len(motion), job, ids, m)
        assert key
        vertices = (c.c_float*(n*8))()
        vb = device.create_buffer(size=n*32, usage=wgpu.BufferUsage.VERTEX | wgpu.BufferUsage.COPY_DST)
        ib = device.create_buffer_with_data(data=bytes(ids), usage=wgpu.BufferUsage.INDEX)
        image = (Image.open(web/item["texture"]).convert("RGBA") if item["texture"]
                 else Image.new("RGBA", (1, 1), (245, 245, 245, 255)))
        tex = device.create_texture(size=(*image.size, 1), format="rgba8unorm",
                                    usage=usage.TEXTURE_BINDING | usage.COPY_DST)
        queue.write_texture(dict(texture=tex), image.tobytes(), dict(bytes_per_row=image.width*4), (*image.size, 1))
        x, z = (.42, -.9075) if job == 1 else (.8, -.6)
        view = [x,0,z,3.2,z*.25,.9682,-x*.25,1.7,z*.9682,-.25,-x*.9682,.1,-z*4.841,1.25,x*4.841,20]
        uniforms = [device.create_buffer_with_data(data=pack(f"<{len(row)}f", *row), usage=wgpu.BufferUsage.UNIFORM)
                    for row in (view, item["tint"])]
        resources = [dict(buffer=b) for b in uniforms]+[tex.create_view(), device.create_sampler()]
        group = device.create_bind_group(layout=pipeline.get_bind_group_layout(0),
                  entries=[dict(binding=i, resource=r) for i, r in enumerate(resources)])
        frames = []
        for row, phase in enumerate((.0371, .5643, .0371)):
            assert lib.sample(key, (c.c_float*1)(phase), 1, item["weight"], vertices, n)
            for i in range(0, n*8, 8):
                for k, center in enumerate(item["center"]):
                    vertices[i+k] = (vertices[i+k]-center)*item["scale"]
            queue.write_buffer(vb, 0, bytes(vertices))
            encoder = device.create_command_encoder()
            render = encoder.begin_render_pass(
                color_attachments=[dict(view=color.create_view(), load_op="clear", store_op="store",
                                        clear_value=(.038, .065, .11, 1))],
                depth_stencil_attachment=dict(view=depth.create_view(), depth_clear_value=1,
                                              depth_load_op="clear", depth_store_op="discard"))
            render.set_pipeline(pipeline)
            render.set_bind_group(0, group)
            render.set_vertex_buffer(0, vb)
            render.set_index_buffer(ib, "uint32")
            render.draw_indexed(m)
            render.end()
            queue.submit([encoder.finish()])
            raw = queue.read_texture(dict(texture=color), dict(bytes_per_row=1280), extent)
            frame = Image.frombytes("RGBA", extent[:2], bytes(raw)).convert("RGB")
            frames.append(frame)
            if row < 2:
                sheet.paste(frame, (320*job, 600*row))
        assert frames[0] == frames[2]
        changed = sum(max(pixel)>16 for pixel in ImageChops.difference(*frames[:2]).get_flattened_data())
        assert changed > 100
        print("native changed pixels", job, changed)
        lib.release_clip(key)
        for owned in [vb, ib, tex, *uniforms]:
            owned.destroy()
    sheet.save(output)
    device.destroy()
