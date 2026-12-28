# Start from a source kit

Try the [jump regression exercise](JUMP.md) for a scripted
source-kit edit, cross-host replay and verified repair.

Use a trusted checkout with the [Linux toolchain](../../../docs/SDK.md).
The native exercise needs Python 3.10+, Git, curl, shasum, tar and a C
toolchain for Blood. The optional web path adds wasm-ld, Playwright and
Chromium. Set `CHROMIUM` if it is outside `/usr/bin/chromium`.

## Find an API and a local check

```sh
cli="$PWD/tools/cli/bloodsport"
scripts/bootstrap.sh
export PATH="$PWD/.tools/blood:$PATH"
"$cli" api --guide
"$cli" api --guide --package bs_replay --symbol bs_replay.record_json
"$cli" api --search "record_json" --limit 3
```

The guide extends the existing compiler-backed `api` command. At the SDK
root it shows each selectable workspace package, one public signature,
direct example consumers, capabilities, dependencies and commands to run
from that workspace. `pack_flags` gives the minimum packing options for
the Blood package. For host sources such as the graphics adapters, also use
`--with-hosts`. The checkout's `kit_only` names require an installed or
extracted kit workspace to inspect their symbols.

Use `--package` for up to 25 signatures and `--limit` to change that number
(1–200). Use `--symbol` for exact spelling including any type qualifier.
Plain `api --package NAME` returns the full public inventory. Search and
example-only queries remain separate modes. Use `--workspace DIR` to
inspect a different trusted workspace, including an external application.
Its paths, consumers and signatures come from that workspace. The host table
always describes the CLI checkout's [documented validation](../../../docs/VALIDATION.md#platform-compatibility).
It includes limits and bootstrap-only targets. It does not probe hardware.

`listed_tests` comes from Blood's local test listing. Zero means no matching
tests. Null means the listing was unavailable. The guide omits direct test
execution when any package in the dependency chain needs FFI or the
workspace graph is incomplete. Check `ffi_packages` for those packages
(null for an unresolved chain). Discovery
does not run tests or verify a link. Run the listed commands in the selected
workspace and exercise your target.

## Install a starter

```sh
work="$(mktemp -d)"
python3 scripts/sdk.py "$work/kit.tar.gz" --with-extras
"$cli" new "$work/jobs" --template observable --kit "$work/kit.tar.gz"
"$cli" api --guide --workspace "$work/jobs" --package bs_replay --symbol bs_replay.record_json
"$cli" check --project "$work/jobs" --isolated
"$cli" test --project "$work/jobs" --isolated
"$cli" run --project "$work/jobs" --record "$work/trace.json"
python3 scripts/sdk.py "$work/kit.tar.gz" --audit "$work/jobs/sdk" \
  --package bs_replay --package bs_inspector
```

The CLI supplies editable application and host templates. The selected
SDK dependencies come from the archive. The standard installer checks
the source graph, preserves notices and verifies the installation before
publishing the new directory. Keep `sdk/sdk.lock.json` alongside its
sources. `bloodsport.json` records the revision, archive digest and requested
packages. Recheck the installed tree against the trusted archive after edits.
The archive is a local source selection, without the CLI or compiler.
Choose a matching trusted CLI revision. A hash alone cannot establish trust.

| Starter | Pack with | Local entry point |
| --- | --- | --- |
| minimal, observable, decisions, rail | `--with-extras` | Native Blood program |
| graphics | `--with-hosts` | Linux library and Chromium WebGPU using the triangle adapter |
| [physics](PHYSICS.md) | `--with-hosts` | Standalone Linux and browser builds with the pinned Rapier solver |

Combine packing flags to share one archive. See `describe` → `kit_templates`.
For graphics the installer selects `--package gfx --gfx-adapter triangle`.
Reapply those flags when auditing. Web support requires the corresponding
host tools. The CLI copies deployable triangle assets into `web/`, so
audit edits there separately from the installed SDK.

## Run the timed exercise

From a checkout, run the following command. It clones the public repository
into a new directory, bootstraps the pinned compiler with checksum validation,
and keeps the independent clients beside the clone. It uses main by default.
Use `--ref` for a trusted branch or tag. Omit `--web` for the native path.

```sh
lab="$(mktemp -d)/exercise"
python3 tools/cli/walkthrough/start.py "$lab" --web
cat "$lab/timings.json"
cd "$lab"
export PATH="$PWD/bloodsport/.tools/blood:$PATH"
cli="$PWD/bloodsport/tools/cli/bloodsport"
"$cli" run --project rain --isolated --record rerun.json
"$cli" audit --project rain --seed 3 --seed 5 --output rerun-suite
```

The script first tries a core-only kit and checks that a missing helper
leaves no partial project. It reads the packing flags from the guide,
rebuilds the kit, and installs only replay and inspection for the native
client. It replaces the starter with [a water tank](tank.blood.in). The
app defines its own state, delivery order, spill rule and loop. Storage
after three inputs must be 10, 9 and 0 units, with 4 units spilled.
The script resumes after the first command, audits the capacity invariant
and verifies the installed sources again. Inspect `suite/3/candidate/timeline.html`.

The optional client edits the display radius, compares exact alignment and
extent telemetry from four controlled inputs on native and browser hosts,
then audits the graphics install. These measurements cover telemetry only.
For an interactive browser session run `"$cli" run --project meter` and
open the printed loopback address.

### Recorded run

On Linux x86-64 at [53e924b](https://github.com/kcc989/bloodsport/commit/53e924b9aedaba2bad37f83c7a37fdf1d8a335e4)
the full exercise took **86.65 seconds**. The fresh clone took 12.16 s,
Blood 0.0.25 bootstrap took 29.67 s, and the initial API guide took 12.99 s.
The expected missing-helper refusal took 0.20 s. Repacking and installing
took 0.63 s combined. Native and web graphics audits took 2.16 s and
13.85 s respectively. Chromium 156 used SwiftShader. Host dependencies
were already installed and local compiler caches could be warm.
`timings.json` records individual exit statuses and elapsed wall time
on each run. The single expected nonzero status belongs to the missing
helper check.
