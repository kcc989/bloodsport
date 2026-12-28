# Input pressure and timing

Use one FIFO per clock domain. Preserve arrival order for equal timestamps.
Process focus, capture, disconnect and button edges in that same order.
A full queue tells you to drain or retain the event for retry. Counting full
attempts as dropped events would overstate loss whenever retries succeed.

## Pick a drain policy

- **Blood and headless** — use `input.pressure(queue)` for pending, high_water,
  full_attempts, forced_dispatches and clock_rejections. Full attempts include
  successful `enqueue_live` dispatches. These saturating counters last for
  the queue's lifetime. Dispatch transfers the oldest due event to your
  caller. Process it before the next pop. For replay use `pop_due` with
  your own step deadline, including any overdue events after a stall.
- **SDL** — `platform_native.pressure(handle)` returns None for stale handles.
  Check pending before using oldest_ns. Compare it with Host.now_ns() on
  the window thread. A full 512-event window can stall polls on a different
  window. The first blocking window's blocked_polls increments when a pump
  stops. Use poll_any and route by window to make progress. Inspect pressure
  before closing a window if its pending events matter.
- **Browser** — import `eventQueue` from host.js. Pick 1–1,048,576 slots and
  offer each event once. On `"accepted"`, treat the object as queue-owned.
  On `"full"`, drain with take() and retry. On `"out-of-order"`, check the
  time source. take() returns null on empty. discard() returns the number
  abandoned and adds it to pressure().discarded. Draining or discarding
  preserves the timestamp watermark. Start a new queue to rewind.

In the web sample, try `/?capacity=8&batch=1`. Both parameters accept 1–65,536.
Capacity defaults to 256 and the frame budget defaults to capacity. The sample
drains early on full and through blur so held keys clear before the browser
can suspend animation callbacks. Those drains can exceed the frame budget.
The SDK leaves this decision to the caller.

For mouse moves, `attach(canvas, emit, config, {coalesced:true})` opts into
individual samples from getCoalescedEvents when available. Otherwise the
adapter emits the parent move once. The default emits only the parent.
Timestamps come from host dispatch. Each attachment's nowNs() and SDL's
clock within one window session clamp backward steps. Browser
clockCorrections() counts regressing reads. A clock can stall until it
catches up. Preserve sequence and start fresh after changing clock domains.

## Reproduce the burst

From the workspace root with Blood 0.0.25, Clang, SDL2 headers and library,
wasm-ld, Python Playwright and Chromium installed, run

```sh
CHROMIUM=/usr/bin/chromium python3 examples/platform-only/tests/burst.py
```

Omit CHROMIUM for Playwright's bundled browser. The harness uses a temporary
loopback server, SDL dummy windows and injected events. Focus and pointer
lock on dummy, browser pointer lock, four underlying samples per pointer
event and the browser controller are simulated. Chromium blurs and refocuses
a real canvas. Browser device transitions are checked separately. The common
recording excludes host-specific capture and device notifications.

Both hosts produce 4,096 relative moves, 4,096 absolute moves after blur,
2,048 alternating axis reports, two key downs, one key up, blur and focus.
The test compares all 10,245 ordered payloads and verifies nondecreasing
timestamps independently. Native Blood and Chromium WASM replay both
recordings with two presses and two releases. The native sample reducer also
checks relative totals of (2048, -8192) and the axis range.

One shared Linux worker run with SDL 2.32.4 and Chromium 156 gave these
queue residence times in milliseconds. Rerun locally for your workload.

| Source | Peak | Blocked or full attempts | p50 | p95 | p99 | Max | Burst ms |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| SDL dummy | 512 | 1 | 19 | 28 | 28 | 28 | 36.821 |
| Chromium drain 1 | 256 | 9989 | 3.3 | 10.1 | 13.5 | 16.9 | 172.6 |
| Chromium drain 64 | 256 | 157 | 2.5 | 12.4 | 19.9 | 21.9 | 172.0 |

SDL measures injected timestamp to poll in whole milliseconds after pushing
the full burst. Chromium measures host emission to take while dispatch and
WASM recording interleave. Burst totals include generation and draining.
The different boundaries prevent direct host speed comparisons. Timings vary
with scheduling and garbage collection. These checks cannot detect upstream
OS queue loss, browser filtering, changes between controller polls, or measure
physical device or display latency.
