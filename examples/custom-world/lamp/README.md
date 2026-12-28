# Hold-to-light input and event journal

Run this independent native application from the checkout root with Blood
0.0.25 and its native toolchain available.

```sh
echo '[1,0,1,0,1,1,2,0]' | python3 examples/custom-world/lamp/run.py
echo '[3,4,1,5,0]' | python3 examples/custom-world/lamp/run.py
```

The runner stages a temporary workspace with the application, input,
bs_action and bs_clock. It checks the packages, runs tests, builds the
executable and verifies two scenarios before forwarding stdin. Each number
is one event and one application tick.

| Input | Event |
|---|---|
| 0 | Space up |
| 1 | Space down |
| 2 | Focus lost |
| 3 | J down |
| 4 | K down |
| 5 | J up |

The application maps Space or J+K, detects action edges and publishes only
actual lamp changes. The lamp reader polls immediately. An audit reader
polls after every fourth input using a two-entry history. The first sequence
produces six changes. At tick 3 the audit reports two overwritten events and
reads changes from ticks 2 and 3. A repeated key does not toggle the lamp.
Focus loss releases the action. In the second sequence, releasing J while
Space remains down keeps the lamp lit.

The [application](main.blood.in) owns this order and policy. The journal
stores no callbacks and the clock only reports whether work is due.
