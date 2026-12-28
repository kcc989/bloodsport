# Updating a rig without rebuilding its static inputs

The ordinary rig viewer has a fixed floor and sun. With all requested
actors in view, their order is fixed and each joint palette depends on
the animation tick and actor count alone. This lets the application
choose the following paths after running Blood visibility checks.

| Change | Queue writes | Bytes for 1 / 10 / 50 robots | Compute / indexed draws with shadows |
| --- | ---: | --- | --- |
| New scene or combined camera and pose | 3 | 704 / 5,456 / 26,576 | 1 / 3 |
| Pose alone | 1 | 528 / 5,280 / 26,400 | 1 / 3 |
| Camera alone | 1 | 64 / 64 / 64 | 0 / 2 |
| Duplicate browser animation step with unchanged controls | 0 | 0 | 0 / 0 |

Each original robot has 11 joints with 48 bytes per affine transform.
Palette replacement saves two writes, the 112-byte view and 64-byte floor.
Moved vertices still cast moving shadows. A camera move alone can use the
existing [redraw contract](DENSE.md#contract) because this scene has
camera-independent light projection, draw order and level of detail.

## Using the lit adapter

First submit a complete frame. To change only joint matrices, call
`target.repose(transforms)` with a Uint8Array or record
`lit_repose(&pass, queue, encoder, output, joints, bytes)` and submit.
Supply exactly the active nonempty palette in the original instance order.
The same device, output size and format, draw layout, receiver data,
lighting, material ranges, morph weights and placement must remain valid.
The slot retains its most recently uploaded camera, including redraws.
Submit each native encoder before writing to the slot again. After
discarding an encoder, resizing or replacing a device, start with a full
frame. Neither method creates a new persistent GPU resource.

The viewer uses full updates on partial visibility, count or shadow changes,
CPU skinning, studio lighting and morph layouts. Use `?full` to disable the
optimization in the playing browser viewer. The adapter cannot infer
whether a caller's visibility or sorting decisions have changed. Equal
counts for two partial lists do not guarantee equal actors.

## Reproduction

Use the [Linux kit prerequisites](README.md) and run from the repository root.

```sh
set -o pipefail
examples/rig-view/check_kit.sh --reuse | tee /tmp/rig-reuse.log
```

The isolated installation includes only the lit adapter and the required
Blood packages and source dependencies. The test drives two independent
histories at 960×540 with 1024² directional shadows. It alternates order
within each pair. Steps 0–7 advance the clip six ticks at a time.
Steps 8–14 orbit at tick 42. Browser tests intercept the animation clock
and drive the actual viewer with button and pointer events. They count
queue writes, dispatches and draws and compare visible canvas screenshots.
A separate sequence checks duplicate ticks, combined changes, resize,
partial visibility, restoring the list and toggling shadows.

For a physical Linux GPU use the hardware ICD and run the native command
below after building. Check the printed adapter and type before interpreting
results. The automated browser runner explicitly selects SwiftShader.

```sh
unset VK_ICD_FILENAMES VK_DRIVER_FILES BS_ALLOW_NONCOMPLIANT
examples/rig-view/build.sh
RIG_CPU=0 RIG_LOW=0 examples/rig-view/native.sh --reuse
```

Native `reuse` rows give count, step, incremental flag, bytes, preparation,
recording including queue writes, completion and optional skin, shadow and
camera milliseconds. Browser `sample web` rows combine preparation and
submission in one field. Completion starts before preparation and includes
the queue drain. It excludes image readback, timestamp mapping, initialization
and presentation. A missing pass has −1 in timestamp output.

## Installed software run

[Samples](evidence/reuse.csv) from Linux x86-64, Blood 0.0.25,
wgpu-native 29 and Chromium 156.0.8078.79 with SwiftShader. All 45 pairs
matched byte for byte on native and exactly in browser RGB. Native and
browser differed by at most one RGB level. These checks cover the robot
and these poses and views only. The companion window test exercised
interactive resize and scrub on X11 with llvmpipe.

Completion medians in ms, full / incremental. Each cell uses six pairs,
steps 2–7 or 9–14, after the initial frame and one warmup per change.

| Robots | Native pose | Browser pose | Native orbit | Browser orbit |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 75.74 / 83.64 | 39.70 / 34.20 | 46.53 / 41.41 | 39.00 / 41.45 |
| 10 | 74.43 / 105.41 | 69.80 / 88.50 | 82.14 / 74.73 | 65.25 / 114.00 |
| 50 | 149.91 / 102.36 | 208.15 / 138.95 | 96.29 / 124.22 | 108.55 / 101.80 |

Independent phase medians for 50 actors in ms, full / incremental.
Host time includes preparation and recording, plus submission in the
browser. The last three columns use pass timestamps. Skipped passes
have no duration. Independent medians need not add up to completion.

| Host and change | Host | Skin | Shadow | Camera |
| --- | ---: | ---: | ---: | ---: |
| Native pose | 0.092 / 0.067 | 3.52 / 3.96 | 11.62 / 11.53 | 134.32 / 86.62 |
| Browser pose | 0.40 / 0.60 | 4.86 / 4.01 | 14.86 / 23.85 | 176.53 / 108.94 |
| Native orbit | 0.079 / 0.064 | 2.36 / — | 9.04 / — | 83.52 / 123.16 |
| Browser orbit | 0.30 / 0.40 | 3.47 / — | 12.29 / — | 94.76 / 96.27 |

The unchanged camera pass dominated and varied widely on this shared CPU.
The 50-actor pose result owes most of its apparent gain to that variation.
The native 50-actor orbit and browser 10-actor orbit were slower even after
removing two passes. These short runs establish fewer writes and commands
and identical tested images. A consistent frame-time improvement and
physical GPU performance remain unverified.
