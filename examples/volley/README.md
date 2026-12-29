# Volley

3D pong in a glass court. Move the paddle in two directions and send the ball
past five rivals. The first side with 5 points wins a match.

![The court with both paddles and the ball](evidence/court.png)

- Move with the mouse, a finger, the arrow keys, WASD or a gamepad stick. Click, tap
  or press Space, Enter or the first gamepad button to serve.
- The place where the ball hits the paddle aims it. A hit near the edge goes wide.
- A paddle that moves during the hit spins the ball, and the ball bends back.
  A ball with spin is harder for the rivals.
- The ball gets faster with each hit, and each point starts slow again.
- The side that lost the point serves. The side that is behind has a larger paddle.

## Run

From the repository root run

```sh
scripts/bootstrap.sh
examples/volley/build.sh &&
  python3 -m http.server 8097 --bind 127.0.0.1 --directory target/volley/web
```

Open http://127.0.0.1:8097/ in a WebGPU browser. Add `?demo` to let the
computer play, `?level=3` to start with the third rival, or `?seed=7` to get
the same match each time.

For a window, on Linux with the SDL2 headers or on macOS with SDL2 from
Homebrew, run

```sh
eval "$(scripts/bgpu.sh)"
examples/volley/build.sh --native
target/volley/volley
```

The first build takes about two minutes. F changes full screen and Escape
stops. Add `--demo` to let the computer play.

## Test

- `blood test examples/volley` tests the rules, the input, the graphics commands and the sounds.
- `examples/volley/check_web.py` plays the built game in Chromium. It needs
  Playwright and Pillow. Set `CHROMIUM` to the browser path.
- Both play the same 50 seconds of a match and expect the same exact state.

## Code

- [game.blood](game.blood) has the rules, the rivals and the physics world.
- [view.blood](view.blood) has the camera, the sparks and the graphics commands of a picture.
- [app.blood](app.blood) turns window events into paddle movement and keeps the time.
- [sound.blood](sound.blood) makes all sounds.
- [shaders](shaders) draw the court. The glow comes from the bloom stages of `gfx`.
- [web](web) and [native](native) are the two hosts. They share all of the above.

## What this test of the SDK found

The game was first built outside the checkout, from an installed source kit.

What worked:

- The ball never went through a wall or a paddle, at up to 32 m/s with one physics
  step for each 1/120 s. It kept its speed at each bounce.
- The browser and native builds play exactly the same match.
- The same graphics commands and shaders draw both versions.

What was hard, and what changed after this test:

1. **There was no guide for your own shaders.** Now [there is one](../../packages/gfx/README.md),
   with example code for the browser and for a window.
2. **A wrong cleanup stopped the native program.** `Screen.show` also frees the view of the
   frame. Now `Screen.view` gives this view, and both say who frees it.
3. **A new window size compiled the bloom shaders again.** Now `bloom_unsize` and
   `bloom_resize` keep the pipelines.
4. **The bloom shaders had to be joined by hand.** Now `gfx.bloom_shaders` and
   `bloomShaders` in `commands.js` do it.
5. **There was no text for a native window.** Now `gfx.write_text` and `text.wgsl` draw it.
6. **A sound could not change its pitch.** Now `Mixer.pitch` and the last argument of the
   browser's `play` do it. The game makes one hit sound for the 12 notes of a rally.
7. **An export cannot fill a browser buffer inside `std.hot.try_with_box_mut`.** It must
   take the value out and put it back, as Topple does. This is a limit of Blood, so it stays.
