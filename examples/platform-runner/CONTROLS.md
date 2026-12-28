# Portable action bindings

The [runner model](model/pad.blood) shows one application policy. Each
source has one logical controller slot. The profile names that slot and
the recording retains session-local device IDs plus each Start press.
Replay therefore reconstructs assignments without enumerating live
hardware. A different product could keep several slots per source.

## Integrating in Blood

1. Depend on `input` for pure profiles, mapping and recording. Declare
   `platform` separately for schedules and capability results. Grant
   `platform_native.Host` only where the application creates and pumps
   SDL windows. On the web call `attach(canvas, emit)` from
   [host.js](../../backends/platform-web/host.js) once per canvas.
2. Bound the input before reading it. Call `input.load_controls` with a
   caller-owned array for the expected number of rows. Validate application
   constraints (action IDs, contexts, supported codes, slot ownership)
   before installing the new set. Build fresh bindings with
   `input.control_mapping`. Keep bindings and actions local to each stream.
3. Create `input.pad_slot(1)` and explicitly assign the chosen session ID
   with `input.assign_pad(mut slot, .Some(id), event.t_ns)`. Feed its
   returned release into `input.map_action` for each affected action.
   This clears stale holds even if the new device already has a button
   pressed. Pass `.None` to revoke. A physical ID of zero is valid.
4. For every controller event, call `input.route_pad` once per applicable
   slot and distribute the resulting logical event to the actions. Route
   keyboard and mouse events directly. Apply blur and close to all local
   actions, then discard their session assignments. Keep equal timestamps
   in delivery order. Do not process the same controller through multiple
   slots unless that is intentional.
5. Context 0 is global. Other bindings participate only when selected.
   `input.select_context` resamples held controls without requiring a new
   event. If context changes depend on external UI, record those changes
   alongside BSIR. This example instead derives context from the source.
   Keep polling independent of simulation and drawing. Browser
   `pollPads()` sees snapshots and cannot recover transitions between polls.

## BSIP 2.0

All fields are little endian. Save 1–64 rows in exactly 8 + 48 × count
bytes using `input.save_controls`. Maximum size is 3,080 bytes. Header
bytes are ASCII BSIP and u32 0x00020000. Each row has u32 action, u32
context and two 20-byte controls. Each control has u32 tag, u32 slot,
i32 code, i32 deadzone and i32 threshold. Unused columns must be zero.

| Tag | Source | Code | Slot |
| --- | --- | --- | --- |
| 0 | Absent second control | 0 | 0 |
| 1 | Physical key | 1–511 | 0 |
| 2 | Mouse button | 1–5, primary is 1 | 0 |
| 3 | Standard controller button | 0–16 except 6 and 7 | 1–8 |
| 4 | Left X/Y, right X/Y | 0–3 | 1–8 |

Only axes accept deadzone and threshold. Raw values span −32767…32767.
For deadzone D in 0…32766 and nonzero threshold T in −32767…32767,
the inclusive cutoff magnitude is D + ceil((32767 − D) × |T| / 32767).
Positive thresholds activate at or above the cutoff. Negative thresholds
activate at or below the negated cutoff. This is a per-axis digital
threshold with no hysteresis. Identical physical controls cannot form
a chord. Multiple rows for the same action are alternatives.

The example accepts exactly 104 bytes for two rows, or its original 40-byte
keyboard file. The browser keyboard adapter currently translates letters,
arrows, Space and Escape. Applications must restrict their profiles to
keys exposed by their chosen host. Touch contacts and pointer capture are
transient and have no persistent binding in this format.

## Host support and remaining limits

| Service | Native SDL | Browser |
| --- | --- | --- |
| Window and framebuffer | `create`, `metrics`, `monitor`, `close` | App-owned canvas, `metrics()`, current screen only, detach listeners |
| Clock and focus | `std.sys.Clock`, `poll_any` or `poll_entry` for text | rAF, visibility and focus events, performance timestamps |
| Capture and fullscreen | Check `capture` and `fullscreen` results | Request from a gesture, observe lock change and failure |
| Controller discovery | `controllers` returns typed status, up to eight slots | Poll while focused, then `controllers(ids)`. Convert status with `platform.controller_result` |
| Local reads | `AssetFiles` rooted reads on Linux and macOS builds, [Windows cross-link only](../platform-only/WINDOWS-FILES.md) | Explicitly selected File and `readSelected` or `startSelected` |
| Profile persistence | Caller-owned binary stdio | Local file selection and explicit download |

A zero count is distinct from Unsupported, Denied or Closed. A short ID
buffer requires a fresh snapshot. On permission loss the browser releases
prior pads through removal events. Same-index replacements with identical
metadata and no observable disconnect remain indistinguishable.
See the [clipboard effect and services](../platform-only/SERVICES.md).
See [bounded exports](EXPORT.md) for recording saves. No general writable filesystem or browser
monitor enumeration is provided here. Never grant filesystem access
implicitly for profile loading. See the [host checks](../platform-only/README.md)
for lifecycle, text, asset transport and target-specific limits.

## Measuring replay cost

Run `./run.sh bench` with Node to build the same WASM module and time 200
replays of a full 512-event buffer after 20 warmups. The trace alternates
center and the inclusive cutoff after a Start claim. Each replay must
yield 256 presses. The mean includes profile decoding and BSIR validation,
excludes file I/O and rendering, and is specific to the local runtime.
