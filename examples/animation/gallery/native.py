"""Optional offscreen native check with the installed WebGPU shader."""
import ctypes as c
from pathlib import Path

import numpy as np
from PIL import Image

import asset_gpu


def capture(lib, jobs, output):
    web = Path("web")
    sheet = Image.new("RGB", (320*len(jobs), 1200))
    for job, item in enumerate(jobs):
        n, m = item["n"], item["m"]
        mesh, motion = [(web/f"{job}.{suffix}").read_bytes() for suffix in ("mesh", "motion")]
        ids = (c.c_uint*m)()
        key = lib.retain_clip(mesh, len(mesh), motion, len(motion), job, ids, m)
        assert key
        vertices = (c.c_float*(n*8))()
        image = (Image.open(web/item["texture"]).convert("RGBA") if item["texture"]
                 else Image.new("RGBA", (1, 1), (245, 245, 245, 255)))
        x, z = (.42, -.9075) if job == 1 else (.8, -.6)
        view = [x,0,z,3.2,z*.25,.9682,-x*.25,1.7,z*.9682,-.25,-x*.9682,.1,-z*4.841,1.25,x*4.841,20]
        poses = []
        for phase in (.0371, .5643, .0371):
            assert lib.sample(key, (c.c_float*1)(phase), 1, item["weight"], vertices, n)
            for i in range(0, n*8, 8):
                for k, center in enumerate(item["center"]):
                    vertices[i+k] = (vertices[i+k]-center)*item["scale"]
            poses.append(np.array(vertices, np.float32))
        frames = asset_gpu.draw_mesh(poses, np.array(ids, np.uint32), view, item["tint"], np.array(image), (320, 600))
        for row in range(2):
            sheet.paste(Image.fromarray(frames[row]).convert("RGB"), (320*job, 600*row))
        assert np.array_equal(frames[0], frames[2])
        changed = int((np.abs(frames[0].astype(int)-frames[1])[:, :, :3].max(axis=2) > 16).sum())
        assert changed > 100
        print("native changed pixels", job, changed)
        lib.release_clip(key)
    sheet.save(output)
