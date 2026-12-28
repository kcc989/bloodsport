# Use Bloodsport from an application

For a headless-only workspace with an application-selected scheduler, use [Pulse replay](../../examples/platform-runner/external/README.md#run-without-a-display-or-native-sdk).

For an interactive standalone SDL and browser app with asset selection, export and replay, see [Pulse](../../examples/platform-runner/external/README.md).

Start with Blood 0.0.25 and a pinned Bloodsport checkout. For an offline
reader, run these commands from the checkout. They create an independent
workspace with only the pure packages and the standalone replay app.

```sh
sdk=$PWD
app=$(mktemp -d)
cd "$app"
cp -R "$sdk/packages/input" "$sdk/packages/platform" "$sdk/backends/headless" .
cp -R "$sdk/examples/platform-only/replay" reader
cat >workspace.blood <<'WORKSPACE'
Workspace {
    toolchain: "0.0.25"
    members: ["input", "platform", "headless", "reader"]
}
WORKSPACE
blood check
blood build input_playback.main -o reader-cli
```

Run `./reader-cli < recording.bsir` or `./reader-cli --legacy < recording.bsir`.
Use `--samples` for pointer and stick data, `--gestures` for touch and scroll,
or `--actions` for an example of application-owned contextual bindings.
Change [reader/main.blood](../../examples/platform-only/replay/main.blood)
and [reader/profile.blood](../../examples/platform-only/replay/profile.blood)
to select your own sources, simulation boundaries and action meanings.
The reader takes Stdio and Env for its CLI. The three libraries require
no display, device access or renderer.

## Connect a live host

- For SDL add the complete [native backend](../../backends/platform-native)
  and allow FFI on that dependency as in the [probe manifest](../../examples/platform-only/package.blood).
  Install SDL2 development headers and libraries. Drain `poll_any` on the
  main thread, or use `poll_entry` for text. Route each owner before
  sampling. Release surfaces before consuming window handles with `close`.
- For the web use the [WASM bridge](../../backends/platform-web) and
  `attach(canvas, enqueue)`. Poll standard controllers at an application
  boundary, query browser capabilities, and call the returned function to
  detach. See [the host probe](../../examples/platform-only/index.html).
- In both loops keep one set of controls per logical source. Drain tied
  timestamps in arrival order. On blur or close release held state. Recheck
  device identity on reconnect before assigning logical slots. Reset
  presentation pacing on resume. Treat hotplug and permission errors
  separately. See [host service limits](../../examples/platform-only/SERVICES.md).

For the optional checked format use `--pack` and `--checked`. Before playing external bytes, follow the [recording compatibility contract](../input/COMPATIBILITY.md).
