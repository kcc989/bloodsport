# Topple

Stack slabs with one button. A crane moves a slab from side to side. Press
Space, click, tap or press the first gamepad button to drop it. A centered
slab gives one more point. When the top slab is off center, the crane moves
between it and the middle of the tower, which has an orange mark on the rail.
Drop the slab nearer to the mark to move the tower back. The round
ends when a slab falls to the ground or stops below the top of the tower, or
when the tower has 40 slabs above its base.

![A tower of slabs](evidence/tower.png)

## Run

Install Rust with the `wasm32-unknown-unknown` target and LLD. From the
repository root run

```sh
scripts/bootstrap.sh
examples/topple/build.sh &&
  python3 -m http.server 8096 --bind 127.0.0.1 --directory target/topple/web
```

Open http://127.0.0.1:8096/ in a WebGPU browser. Add `?demo` to let the
computer play, or `?seed=7` to get the same slabs each time.

## Test

- `examples/topple/test.sh` tests the rules with the native solver on Linux.
- `examples/topple/check_web.py` plays the built game in Chromium. It needs
  Playwright and Pillow. Set `CHROMIUM` to the browser path.

## Code

- [game.blood](game.blood) has the rules, the physics world and the clock.
- [view.blood](view.blood) makes the boxes and the camera for the lit renderer.
- [lib.blood](lib.blood) has the functions that the browser calls.
- [app.js](app.js) sends input, plays sounds and draws each frame.

## What this test of the SDK found

The game was first built outside the checkout, from an installed source kit.
The kit project and this example gave the same `topple.wasm`.

1. **Game state cannot cross the export boundary.** `physics.World`,
   `physics.Body` and `input.Binding` are not C records, so an export cannot
   take a slice of a struct that has them. No example shows how to keep typed
   state between browser calls. This game uses `std.Unsafe` and an address.
2. **Tall stacks fall.** Towers fell at 25 to 31 slabs, also when the drops
   were accurate and with more solver iterations. A motionless, aligned stack
   of 40 boxes fell after 20 to 25 ticks. A program that uses only Rapier
   0.22.0 fell at the same ticks for the settings compared, so the SDK
   adapter is not the cause. This game makes the lower slabs fixed.
3. **The lit renderer has a fixed scene style.** The sky color and a fog that
   starts 2 m from the world origin are constants in the basic lit shader. It
   has no multisampling, so box edges are not smooth.
4. **`World.add` has no start rotation.** Use `World.recreate` or `set_state`.
5. **A touch binding needs a contact number.** It cannot mean "any touch".
6. **The physics starter only draws a triangle.** To get lit 3D boxes you must
   install the packages yourself and write the page and the build script.
