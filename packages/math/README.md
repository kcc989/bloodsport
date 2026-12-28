# bs_math

A pure single-package dependency. Register `packages/math` as a workspace
member and declare `Dep { name: "bs_math" }`. The local kit installer accepts
`--package bs_math`. There are no FFI grants, physics worlds or renderer handles.

Use finite, scene-scale f32 coordinates, right-handed with +Y up and the
camera looking down −Z. Angles are radians. Matrices act on column vectors
with columns stored consecutively. `parent.compose(child)` applies the child
first. `point` includes translation and `vector` omits it. Quaternions are
Hamilton XYZW with identity as the default. Normalize before rotating.
The inherited normalization falls back to identity for degenerate quaternions.

```blood
let eye = bs_math.v3(0.0, 0.0, 4.0)
let ray = bs_math.Ray { origin: eye, direction: bs_math.v3(0.0, 0.0, -1.0) }
let box = bs_math.Aabb { min: bs_math.v3(-1.0, -1.0, -1.0), max: bs_math.v3(1.0, 1.0, 1.0) }
if ray.intersect(box, 10.0) is .Some(hit) { assert hit.enter == 3.0 }
```

- `V2` and `V4` expose dot and linear interpolation. `V3` includes component
  bounds, distance, cross product and reflection. `Quat.slerp` clamps time.
- `Transform3D.look_at` gives a camera **pose**. Use its `inverse()` for
  the view transform. The inverse rejects absolute determinant below
  1e-12 and nonfinite results. No general Mat4 inverse is supplied.
- `perspective` uses vertical field of view, width divided by height, and
  positive near and far distances. Depth after division is 0 at near and
  1 at far. `Mat4.project` rejects nonpositive W and leaves clipping to the caller.
- `Ray.intersect` returns a closed parameter interval. Distance equals
  the parameter only for unit directions. Components below 1e-12 in
  magnitude count as parallel. Invalid inputs and misses both return None.
  Avoid extreme magnitudes that overflow intermediate products.

## Source and checks

[Bloodshot MIT](../../vendor/bloodshot/LICENSE) at the [locked revision](../../vendor/bloodshot.lock)
supplies vector and affine operations, quaternion and Mat3 routines, Mat4
composition, slab and inverse helpers. [The extractor](extract.py) lists all
source paths and inclusive line ranges. It changes the namespace, exposes
the private Mat3 operations, renames rigid types and converts the f64
homogeneous operations to f32. The upstream layer projection assumes +Y down
and UI rectangles. The local perspective helper uses WebGPU coordinates.
The selected Blood standard library supplies scalar trigonometry and
finite checks. Run `scripts/check.sh` for source verification, or
`blood test packages/math` for two upstream tests and four SDK tests.

On Linux x86-64 Xeon Platinum 8573C, Blood 0.0.25, `packages/math/bench.sh`
measured 3.02 ns median and 3.34 ns p95 per optimized pick in a 64-direction
sweep. The compiler can fold constant box and origin calculations. This
benchmark excludes scene traversal and host overhead.
