# Reopening an edited physics world

Run from the repository root with the physics toolchain, Python 3 and Playwright. Omit both web flags for Linux only.

```sh
examples/physics/recovery/build.sh --web
CHROMIUM=/usr/bin/chromium python3 examples/physics/recovery/verify.py --web
```

## What survives

[The Blood application](recovery.blood) settles two boxes on a fixed floor for three seconds at 120 Hz. It sets five world iterations, changes one box to 3 kg, disables automatic sleep on it and adds two local solver iterations. The second box stays asleep. The fixture optionally adds a contact rule and replaces the resting box with a 1.08 m high box. It checks that the replacement invalidates the earlier clearance plan. The save precedes the next step, so the old contact points still await refresh.

[The verification harness](verify.py) runs separate writer and reader processes and launches a fresh Chromium for each web phase. The reader checks bounds, mass, solver settings, activation, pair state and first-step friction. Over 120 ticks it compares height bits, vertical velocity bits, transition count and the second box's sleeping flag against uninterrupted execution. The same-host traces agreed on Linux x86-64 and Chromium 156. With `--web`, each host also loads the save of the other host and gives the same trace.

Four cases cover plain settings, a contact rule, a pending geometry refresh and a compound with a fixed mass.

The last case uses a single box child inside a compound. After tracing, a second replacement reduces the box height and verifies the fixed 3 kg setting still applies.

A save does not identify the application that wrote it. Keep an external build ID if exact build identity matters.

## Reconstructing a scene deliberately

The application owns the edited dimensions and stable keys 10–12. It writes a separate SceneGraph with explicit masses, current transforms, settings and rule. Linux and Chromium produced identical BPSC bytes, each host could consume the other's scene and re-encoding was canonical. This example uses explicit kilograms for both dynamic bodies, including the originally density-based control. Preserve the authored density instead if future edits should rescale its mass.

Instantiation starts with zero velocity, no contact cache and awake dynamic bodies. The application checks the default activation and local iteration settings and explicitly reapplies its two overrides. The first step produces two contact starts and the control is awake. Exact restoration retains both contacts and the sleeping control, so the first step produces zero starts. There is no implicit fallback from an incompatible save. Keep the portable description independently if rebuilds are required.

The harness checks rejection of a short buffer, another signature, another version, a wrong length, a corrupt payload and a payload that is cut short.
