# Relay

Guide the survey robot from the green station to the amber pad. Start with
Space or the on-screen control, then press J or Jump to cross the red strip.
A grounded robot waits at the crossing. Pause freezes the solver and pose.
Reset creates a fresh world. Sound is optional.

![Robot ready to cross a marked route](evidence/ready.png)

[View the crossing](evidence/gate.png)

## Run

Use the [manual prerequisites](../../docs/VALIDATION.md) for Rust WASM,
Blood, npm and Chromium. This browser example does not require native
wgpu or SDL. From the repository root run

```sh
scripts/bootstrap.sh
examples/relay/build.sh
python3 -m http.server 8095 --bind 127.0.0.1 --directory target/relay/web
```

Open http://127.0.0.1:8095/ in a WebGPU browser. The build uses the Cargo
lock for Rapier, npm lock for Recast and local Blood packages. The served
directory includes its dependencies and the locally built robot. No CDN
or external service is needed at runtime.

After building, `python3 examples/relay/check_web.py` runs an isolated
Chromium test with SwiftShader. It starts an audio context, checks buffer
source scheduling, drives keyboard and button controls, waits at the gate,
finishes delivery, resets and closes. It captures the ready, gate, delivery
and narrow views under `target/relay`. The audio test does not measure
speaker output.

## How it fits together

- [app.js](app.js) owns the animation callback, input bindings, time debt,
  sound and scene lifetime. It bakes a U-shaped course with Recast, asks
  the [Blood navigation adapter](../../backends/nav-web) for a Detour path,
  then releases the mesh. The route strips follow those returned corners.
- [mission.blood](mission.blood) owns the control rules and explicit 60 Hz
  Rapier calls. It follows the path in XZ, leaving vertical velocity and
  ground contact to the solver. The red strip is an application rule.
  The robot uses a sphere for contact. A rigid transform places the skinned
  vertices at the simulated position.
- The build stages the [rig-view](../rig-view) Blood source unchanged in
  the same WASM module. Its generated robot and [lit pass](../../backends/gfx-web/lit.js)
  provide skinning, indexed rendering, depth and shadows. The host adds
  receiver geometry and chooses the camera.
- The [platform adapter](../../backends/platform-web/host.js) forwards events.
  The [audio adapter](../../backends/audio-web/output.mjs) plays a short
  noise burst for actions and waypoint changes. The application creates
  and closes the audio context.
- The manifest lives in the application. The SDK has no dependency on this
  mission, its five-word state, its update order or an ECS. The host caps
  accumulated work at eight ticks per frame to limit catch-up on slow devices.

This small course uses prepared endpoints. It omits dynamic path replanning,
physical robot joints, terrain collision and network synchronization.
