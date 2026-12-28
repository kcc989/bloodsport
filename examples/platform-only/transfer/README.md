# Reload a tuning value on demand

The [native CLI](poller/main.blood) reads only `tuning.txt` under an
application-selected root. Its [shared Blood validator](tuning/tuning.blood)
accepts one ASCII digit followed by LF. The fixed buffers hold eight bytes.
The platform helper owns neither the poll schedule nor the game settings.

Run from the repository root with Blood 0.0.25, Clang and SDL2 development
files. In an empty temporary directory create a tuning file and start the CLI.

```sh
sample=$(mktemp -d)
printf '7\n' > "$sample/tuning.txt"
examples/platform-only/transfer/check.sh --poll "$sample"
```

Press Enter once per poll. The CLI prints result code, accepted generation
and the first live byte in decimal. Expect `1 1 55`, then `0 1 55`.
Change the file to `3` followed by LF and poll for `1 2 51`. Invalid content
returns −1, a missing file returns −3 and an oversized file returns −9.
The previous value remains active. Send EOF to close the root. The app
never edits the file.

## Reproduce the comparison

With Python, Playwright and Chromium available, run

```sh
export CHROMIUM=/path/to/chromium
examples/platform-only/transfer/check.sh --installed-check
```

The script packs committed sources, installs and audits only platform_native
and platform_web plus dependencies, then builds the example outside the
checkout. Omit the flag to exercise working-tree changes. The fixtures
use disposable local files and a loopback server. The native test preserves
mtime through same-size edits and replaces the directory entry on the last
edit. The [Chromium test](reload.js) creates its own origin-private file
handle and removes it after the test. Both paths expect the generations
`1 1 2 2 2 2 2 3`. Chromium also checks out-of-order completion, abort,
a plain File snapshot and a simulated permission denial. This does not
test a system picker or persistent grants. See the
[platform contract](../../../packages/platform/README.md#poll-for-validated-local-changes).
