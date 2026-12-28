# Continuous pose bounds

![Two index detail levels in the blended crowd](evidence/blended-crowd.png)

The [CC0 Knight](CHARACTER.md) runs in two shared pose groups. Change the
camera and local joint blend continuously, drive both [example shape
channels](MORPH.md) from −2 to +2 and switch between full, filtered and
adaptive submission. These deliberately exaggerated weights can fold the
mesh at the endpoints. Both levels of detail use the same deformed vertices.

## Reproduce

Use the [morph prerequisites](MORPH.md#run) plus meshoptimizer 0.2.30a0
(MIT). The optional simplifier only runs during fixture preparation.

```sh
examples/rig-view/morph.sh --dynamic
```

This builds and audits a standalone SDK from the committed checkout. It
writes captures and timing records to target/rig-view. For the interactive
page and separate checks in a workspace run

```sh
examples/rig-view/build.sh
python3 examples/rig-view/knight.py --morph --mixed
RIG_MORPH=1 examples/rig-view/native.sh --dynamic
python3 examples/rig-view/check_compact.py --dynamic
python3 -m http.server 8765 --bind 127.0.0.1 --directory target/rig-view/web
```

Open [Continuous blend](http://127.0.0.1:8765/compact.html?live). Drag the
slider and release to render the selected blend. Toggle compaction cycles
through the three policies. The sparse case includes a suspended caster
outside the camera and a distant instance entering the conservative volume.

## Choosing bounds

Applications with their own conservative world-space spheres can pass
them directly to [gfx.compact_visible](../../packages/gfx/visibility.blood).
Supply a fresh sphere for each instance after animation. To generate one for
a linear blend skin, see [skin_bounds.blood](../../packages/gfx/skin_bounds.blood)
and [the application](dynamic.blood).

1. Once per mesh, initialize one JointBox per joint. Call include_skin for
   every bind position and its actual joint indices and weights. Pass a
   component-wise displacement margin. For each axis sum the absolute
   position delta of each target times its maximum absolute coefficient.
   The example uses 2 for both limits. Reject the build if any call fails.
2. Evaluate animation and any IK, then call pose_sphere with the same final
   affine rows as the renderer. It transforms each joint's box by interval
   arithmetic, unions the results and encloses the union in a sphere.
   Signed coefficients, shear and nonuniform scale are supported. Every
   normalized nonnegative blend is a convex combination inside that union.
   The method depends on the current palette, so rotations between keyframes
   need no endpoint approximation.
3. Include a numerical allowance in output units. The fixture uses 0.001
   at its scene scale. Reuse a sphere across translated copies by applying
   the same translation to its center. Supply a negative radius to keep an
   instance when no trustworthy bound is available. Rebuild or bypass
   culling when coefficient limits, bind data or influences change. Other
   vertex displacement and nonlinear skinning need their own bounds.

The caller chooses whether to run selection. Here probe_visibility requests
a full test every eighth adaptive update and whenever fewer than 90% of
sources survived the previous adaptive update. Otherwise the application
skips envelope transforms and selection, then submits every source. The
policy never reuses stale visibility decisions.

## Geometry detail

The application groups instances by detail before stable compaction. The
index buffer contains 12,444 full indices, 6,213 simplified indices, then
six floor indices. Set fine_indices and fine_instances on LitDraw in C,
or supply the optional last argument `{fineIndices,fineInstances}` to
litTarget.submit. Both passes draw the detailed prefix and simplified
suffix with matching base instances. The split must be triangle aligned.
The current split supports a single material and excludes the multi-material
paint path. It saves triangle work while retaining full vertex skinning.
Animation sampling policy stays with the caller. This demo uses
animation.sample_locals, blend_locals, pose_skin and joint_rows unchanged.

## Evidence

![Caster retained](evidence/blended-shadow.png)
![Camera-only rejection](evidence/blended-loss.png)

At blend fractions 0, 0.47 and 1, both dense and sparse reference draws
matched filtered and adaptive output exactly on each host. Chromium scene
captures agreed with native within one RGB level. Both tests checked every
GPU-deformed reference vertex against its sphere at these poses, including
rejected rows. The camera-only control lost 75 shadow pixels on each host.
These comparisons keep geometry detail fixed across policies. They do not
measure simplification error against the full-resolution mesh.

[Raw software measurements](evidence/blended.json) use a shared Linux CPU,
SwiftShader, 384×216 color and a 512² shadow map. Each median below covers
five additional moving poses, rotating the order of the three policies.
Times include pose blending, upload, draw submission and queue completion.
They exclude readback, presentation and initialization. The full reference
generates bounds for verification. The adaptive dense path skips that work.

| Host | Sources | Full ms | Filtered ms | Adaptive ms |
| --- | ---: | ---: | ---: | ---: |
| Native | 50 | 146.7 | 141.3 | 140.4 |
| Chromium | 50 | 88.2 | 122.3 | 118.8 |
| Native | 200 | 341.6 | 56.8 | 52.9 |
| Chromium | 200 | 417.2 | 74.8 | 62.6 |

The dense case submits all 50. The sparse case submits 21–22 of 200,
reducing 395,376 upload bytes to 41,672–43,648. Each scene still uses one
skin dispatch and five indexed draws including both shadow draws and the
floor. Five samples on a shared CPU cannot establish a reliable advantage
between the two selection policies. Hardware performance is unmeasured.
