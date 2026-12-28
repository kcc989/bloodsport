# Record and replay scroll and touch

Start `examples/platform-only/proof.sh web`. Focus the canvas, select
**Record input**, scroll or touch inside the canvas, then select **Save
recording**. Use **Inspect local recording** to see each wheel unit and
the touch counts. No upload is involved. From the repository root run

```sh
examples/platform-only/proof.sh gestures < input.bsir
examples/platform-only/proof.sh actions < input.bsir
```

The standalone [Blood replay package](replay/main.blood) reads up to
16 MiB from stdin. The gesture report uses the same 16-contact bound as
the WASM export. It reports source 1 as eleven comma-separated integers.
The first eight are x,y pairs in pixel, line, page and step order. Divide
by 256 for whole units. The last three count downs, successful ups and
cancellations. The [application profile](replay/profile.blood) routes
vertical pixel impulses to a second action while the first contact is down.
Another contact cannot steal the modifier. A new down can claim it after
release, cancellation or blur. These are in-memory bindings. BSIP v2 does
not serialize ephemeral contact IDs or wheel impulses.

## Wire compatibility

The BSIR 1.0 layout is unchanged. Earlier readers reject streams containing
new event tags. Exchange these recordings with readers supporting the tags.
Native text events 20 through 23 remain outside BSIR.

| Tag | Meaning | Host |
| --- | --- | --- |
| 24 | CSS pixel wheel | DOM deltaMode 0 |
| 25 | Line wheel | DOM deltaMode 1 |
| 26 | Page wheel | DOM deltaMode 2 |
| 27 | Fractional wheel step | SDL 2.0.18 or newer |
| 28 | Cancel contact by device ID | Pointer cancellation or lost capture |

Wheel axes use signed i32 fixed point with positive right and down, rounded
to the nearest 1/256 unit with ties away from zero and clamped before
storage. SDL flipped direction is corrected first. There is no portable
line height or steps-to-pixels conversion. The pinned [Bloodshot viewer](reuse.json)
applies scroll to its sidebar and camera with up-positive y. This adapter
keeps the ordered burst and leaves UI behavior to the application.

## Diagnostics and limits

- Browser `capabilities(canvas)` exposes wheel API availability, pointer
  events, maximum reported touch points and visual viewport availability.
  The probe reports `viewport()` dimensions in CSS pixels. It falls back to
  layout dimensions when visual viewport data is absent. This is separate
  from canvas framebuffer size. Use `platform_web.pointer_features` with the
  detected pointer and wheel flags. Feature presence does not promise a
  connected device.
- The wheel listener is passive and scoped to the focused canvas. It leaves
  default scrolling intact and ignores Ctrl-wheel zoom. Touch coordinates
  are canvas-local. Configure `touch-action` according to the app. On detach,
  discard application state or supply Close explicitly.
- SDL reports wheel events by target window, suppresses emulated touch mouse
  events and filters suspended windows. The app controls focus routing.
  SDL2 exposes no separate cancellation event here. Blur and close end
  contacts. This adapter uses finger IDs, so separate digitizers reusing
  simultaneous IDs in the same window are unsupported.
- `examples/platform-only/check-headless.sh --x11` uses SDL queue injection
  for fractional scroll and fingers, Xvfb for window lifecycle and Chromium
  mobile emulation for viewport, wheel and tap. Synthetic DOM events cover
  multi-touch cancellation, capture loss and alternate units. A tied BSIR
  stream with injected step records is replayed in WASM and native Blood.
  No physical touchscreen, mobile OS or trackpad is required or verified.
