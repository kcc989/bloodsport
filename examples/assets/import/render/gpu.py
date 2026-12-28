"""Offscreen wgpu equivalent of the installed meshTarget, using its WGSL."""
from pathlib import Path
from struct import pack
import wgpu
from PIL import Image


def capture(item, poses, indices, rgba):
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
    extent = (384, 384, 1)
    usage = wgpu.TextureUsage
    color = device.create_texture(size=extent, format="rgba8unorm", usage=usage.RENDER_ATTACHMENT | usage.COPY_SRC)
    depth = device.create_texture(size=extent, format="depth24plus", usage=usage.RENDER_ATTACHMENT)
    view=item["camera"]
    vb=device.create_buffer(size=poses[0].nbytes,usage=wgpu.BufferUsage.VERTEX|wgpu.BufferUsage.COPY_DST)
    ib=device.create_buffer_with_data(data=indices.tobytes(),usage=wgpu.BufferUsage.INDEX)
    m=len(indices)
    size=(item["width"],item["height"],1)
    tex=device.create_texture(size=size,format="rgba8unorm",usage=usage.TEXTURE_BINDING|usage.COPY_DST)
    queue.write_texture(dict(texture=tex),rgba.tobytes(),dict(bytes_per_row=size[0]*4),size)
    uniforms = [device.create_buffer_with_data(data=pack(f"<{len(row)}f", *row), usage=wgpu.BufferUsage.UNIFORM)
                for row in (view, item["tint"])]
    resources = [dict(buffer=b) for b in uniforms]+[tex.create_view(), device.create_sampler()]
    group = device.create_bind_group(layout=pipeline.get_bind_group_layout(0),
              entries=[dict(binding=i, resource=r) for i, r in enumerate(resources)])
    frames=[]
    for vertices in poses:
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
        raw = queue.read_texture(dict(texture=color), dict(bytes_per_row=1536), extent)
        frame = Image.frombytes("RGBA", extent[:2], bytes(raw)).convert("RGB")
        frames.append(frame)
    device.destroy()
    return frames
