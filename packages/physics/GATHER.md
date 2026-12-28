# Host readback of body positions and poses

Use the [Blood vector calls](README.md#reading-body-vectors-in-bulk) for a
caller-owned slice. Hosts with solver memory access can use the Rapier
[host ABI](../../backends/physics-rapier/src/gather.rs) for one persistent
list per world. Bind once and read all positions or poses with one call
per frame. Use the same instance and thread as the world.

All inputs and results are unsigned 32-bit integers except the read pointer.
Pass `World.host_token()` and `Body.host_token()` from Blood or corresponding
solver IDs from a host. Never persist tokens. Rebuild bindings after restore.

| Call | Result |
| --- | --- |
| `bsp_gather_abi()` | 65536 for version 1.0 |
| `bsp_gather_begin(world,count,width)` | New nonzero token invalidates any previous list and pointer. Count 1–4096, width 3, 7 or 13. Failure returns zero and preserves the previous list. |
| `bsp_gather_bind(world,token,slot,body)` | 1 on success. Slots start at zero. A bad body clears that slot and returns zero. |
| `bsp_gather_read(world,token,count,width)` | Borrowed read-only `const float *` on native or byte offset in solver memory on WASM. Zero on failure. Both sizes must match begin. |
| `bsp_gather_status(world,token)` | 0 invalid world or token, 1 success, 2 size mismatch, 3 slot out of range, 4 unbound or stale body, 5 nonfinite output. Reports the last bind or read for the current list, initialized to 1. |
| `bsp_gather_release(world,token)` | 1 releases current list and invalidates pointer. Invalid token returns zero. Closing a world also frees its list. |

Rows are tightly packed f32 values in slot order, including duplicates.
Width 3 gives body origin XYZ in world meters. Width 7 appends quaternion
XYZW, exactly as returned by component indices 6 through 9. Width 13
appends world linear velocity XYZ (m/s at the center of mass) and angular
velocity XYZ (rad/s). The 52-byte row follows the field order of
`World.capture`. This is an explicit wire layout, independent of Blood
struct padding. Older ABI 1.0 builds reject width 13 at begin. Check the
returned token before using this optional layout. The solver
checks each body's generation every read. A failed read leaves previously
published bytes unchanged. Always check the return value. Reads allocate
nothing. The list and buffers are absent from saves.

Copy before another successful read, release, replacement or world close.
Never free or write the pointer. Reacquire WASM views after any call that
can grow memory. A solver byte offset only addresses that solver's memory.

## JavaScript bridge

Here `s` contains solver exports, `ids` holds the ordered keys and `app`
contains separate Blood WASM exports. Reserve at least `count * width * 4`
bytes at `destination` in application memory.

```js
if (s.bsp_gather_abi() !== 65536) throw Error("unsupported gather ABI");
const count = ids.length, width = 3;
const token = s.bsp_gather_begin(world, count, width);
if (!token) throw Error("invalid gather");
try {
  for (let i = 0; i < count; ++i) {
    if (!s.bsp_gather_bind(world, token, i, ids[i])) throw Error("invalid body");
  }
  // Repeat this block after each application step.
  const ptr = s.bsp_gather_read(world, token, count, width) >>> 0;
  if (!ptr) throw Error("read status " + s.bsp_gather_status(world, token));
  const bytes = count * width * 4;
  new Uint8Array(app.memory.buffer, destination, bytes)
    .set(new Uint8Array(s.memory.buffer, ptr, bytes));
} finally {
  s.bsp_gather_release(world, token);
}
```

See the [Chromium fixture](../../examples/physics/gather.js) run by
`examples/physics/browser_test.py` after `examples/physics/verify.sh --web`.
