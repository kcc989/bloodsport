# Optional transform hierarchy

Install with `--package bs_scene`. The only dependency is `bs_math`, which
supplies Bloodshot's affine composition and an inverse built on its viewer
math. The iterative forest traversal is specific to this package. No scene
object, entity IDs, renderer, allocator or clock are required.

```blood
let child = bs_math.Transform3D.at(bs_math.v3(1.0, 0.0, 0.0))
let parent = bs_math.Transform3D.at(bs_math.v3(0.0, 2.0, 0.0))
let world = [bs_math.Transform3D {}; 2]
let scratch = [0i32; 2]
assert bs_scene.resolve([1, -1], [child, parent], mut world, mut scratch)
assert world[0].origin.y == 2.0
```

Give each root parent -1 and each other node a zero-based index into the
same arrays. Use separate slices. Parents and locals must have equal
length N. Both output buffers need at least N elements. Resolution takes
linear time and four scratch bytes per node. Cycles, bad links, nonfinite
poses or products and invalid lengths return false. Discard partial results
on failure. Empty forests succeed.

To preserve a world pose under another node, compute
`relative_to(world[child], world[new_parent])`. A singular or ill-conditioned
parent can yield None. Stage the new local pose and parent together and
resolve before committing, since a descendant cannot become an ancestor.
Test with `blood test packages/scene`.
