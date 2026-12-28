# Optional dual-motor feedback

Applications decide whether to enable feedback, which live device to target
and when to play. Use a player opt-in and a currently assigned session ID.
Stop before reassigning a device. Keep these side effects out of input replay.
No fallback sends output to the phone or another controller.

After draining the SDL pump, select an ID from `platform_native.controllers`.
The example uses only a known SDL virtual ID. A general application can use
its current assignment and send a pulse from a focused window.

```blood
if platform_native.rumble_support(window,device) is .Ready {
    let pulse = platform.Pulse {strong:42000,weak:777,milliseconds:120}
    let status = platform_native.rumble(window,device,pulse)
}
```

Use `platform_native.stop_rumble(window,device)` to cancel. SDL 2.0.18+
reports support per controller. Ready on submission means SDL accepted
the request. A different window cannot stop the owner's pulse. Drain events
regularly for focus, suspension, close and removal cleanup.

In a focused browser attachment call `host.pollPads()` then select a
standard Gamepad index from `host.controllers(ids)`. Check
`host.rumbleSupport(id) === 1` and call
`await host.rumble(id,42000,777,120)` from an explicit application gesture.
Avoid blocking the event loop on completion. `await host.stopRumble(id)`
resets a pending effect. New pulses can preempt older ones. The browser
requires dual-rumble and reset support and can deny access. Poll after
replacement and require a fresh assignment. Blur, detach and detected
disconnect request cancellation. The host ignores late completions.
An identical replacement without an observed lifecycle or actuator change
cannot be distinguished. Cleanup is best effort after a device is gone.

Both magnitudes are integers in 0–65535, at least one nonzero. Durations are
1–5000 ms. `bs_web_valid_pulse` checks unsigned WASM arguments. The JS host
checks raw numbers before conversion. `platform.feedback_result` decodes
1 Ready (browser playback completed), −1 Failed, −2 Unsupported, −3 Denied,
−4 Closed, −5 Missing, −6 Invalid and −7 Interrupted.

## Reproduce

Run `examples/platform-only/feedback/run.sh --installed-check` on Linux
with Blood 0.0.25, SDL 2.24+ headers and runtime for virtual callbacks,
Xvfb, xauth, Python Playwright and Chromium. Omit the flag for working tree
sources. The native probe refuses pre-existing joysticks. It checks the
selected device, motor values, stop, suspension, unplug, new ID and close.
The loopback Chromium test first queries the actual empty Gamepad API,
then uses synthetic actuators for completion, replacement, denial,
cancellation and stale results. No physical vibration or latency is verified.
