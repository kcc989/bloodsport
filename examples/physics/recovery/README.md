# Reopening an edited physics world

Run from the repository root with the physics toolchain, Python 3 and Playwright. Omit both web flags for Linux only.

```sh
examples/physics/recovery/build.sh --web
CHROMIUM=/usr/bin/chromium python3 examples/physics/recovery/verify.py --web
```

To exercise an older adapter, the local Git history must include [d5457ef](https://github.com/kcc989/bloodsport/commit/d5457ef0435ebcb8b95c219866152f59c13e71b3), the merged physics version before pending contact refresh. This optional comparison builds that commit's locked backend in a separate target directory. It leaves the checkout untouched.

```sh
examples/physics/recovery/previous.sh --web
CHROMIUM=/usr/bin/chromium python3 examples/physics/recovery/verify.py --web --previous
```

## What survives

[The Blood application](recovery.blood) settles two boxes on a fixed floor for three seconds at 120 Hz. It sets five world iterations, changes one box to 3 kg, disables automatic sleep on it and adds two local solver iterations. The second box stays asleep. The fixture optionally adds a contact rule and replaces the resting box with a 1.08 m high box. It checks that the replacement invalidates the earlier clearance plan. The save precedes the next step, so the old contact points still await refresh.

[The verification harness](verify.py) runs separate writer and reader processes and launches a fresh Chromium for each web phase. The reader checks bounds, mass, solver settings, activation, pair state and first-step friction. Over 120 ticks it compares height bits, vertical velocity bits, transition count and the second box's sleeping flag against uninterrupted execution. The same-host traces agreed on Linux x86-64 and Chromium 156. Each reader rejected exact saves written for the other architecture.

| Record | Observed bytes | Current reader | Previous adapter |
| --- | ---: | --- | --- |
| Exact 2, settings | 8,464 | Exact trace | Accepted |
| Exact 3, settings and contact rule | 8,524 | Exact trace | Accepted |
| Exact 4, pending geometry refresh and rule | 8,548 | Exact trace | Rejected |
| Exact 5, compound mass policy and pending refresh | 9,010 | Exact trace | Rejected |
| Portable BPSC 3, edited description and rule | 340 | Rebuilt on both targets | Outside this comparison |

Schema 5 uses a single box child inside a compound. After tracing, a second replacement reduces the box height and verifies the fixed 3 kg setting still applies.

For schemas 2 and 3 the previous adapter reproduced all 120 height samples, then the current reader also reproduced the full trace from a save re-encoded by that adapter before stepping. This evidence covers the two pinned builds and these fixtures. The older schema 1 test uses a locally constructed legacy payload. Neither the envelope nor the CRC identifies a particular application commit. Keep an external build ID if exact build identity matters.

## Reconstructing a scene deliberately

The application owns the edited dimensions and stable keys 10–12. It writes a separate SceneGraph with explicit masses, current transforms, settings and rule. Linux and Chromium produced identical BPSC bytes, each host could consume the other's scene and re-encoding was canonical. This example uses explicit kilograms for both dynamic bodies, including the originally density-based control. Preserve the authored density instead if future edits should rescale its mass.

Instantiation starts with zero velocity, no contact cache and awake dynamic bodies. The application checks the default activation and local iteration settings and explicitly reapplies its two overrides. The first step produces two contact starts and the control is awake. Exact restoration retains both contacts and the sleeping control, so the first step produces zero starts. There is no implicit fallback from an incompatible save. Keep the portable description independently if rebuilds are required.

The harness checks rejection of a short buffer, another signature, wrong backend, inconsistent length, corrupt checksum and valid-checksum changes to the schema, architecture and solver iteration count or refresh flag. A valid envelope with zero iterations passes inspection and fails payload validation. These are trusted test fixtures. Never deserialize untrusted Rapier data.
