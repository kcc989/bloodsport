# Desktop capability checks

These local probes exercise the SDL adapter and its wgpu-native surface bridge.
They use only disposable file fixtures and a window. Run as a normal user in
a logged-in session. No downloads, driver changes, elevation, clipboard access
or global input automation are required. Use trusted local dependencies.

| Target | Evidence from Linux | Still requires the target desktop |
| --- | --- | --- |
| Linux x86-64 | Xvfb, SDL 2.32.4, synthetic X11 input, Mesa llvmpipe, 120 presents, 620×320 after resize, rooted file suite | Physical display and device behavior |
| Windows 10/11 x64 | PE32+ links, import checks for seeking, pixel size, HWND handoff and presentation | DLL loading, NTFS restrictions, native events and display |
| macOS 15 arm64 | Mach-O executable links, references to SDL Metal view creation, pixel size and wgpu surface calls | dyld, filesystem behavior, Cocoa input, Retina scaling and Metal presentation |

The file probes reject traversal and link fixtures, cancel and restart a
bounded request, verify suffix bytes and exercise stale tokens. POSIX tests
use symlinks and a FIFO. Windows adds a junction and hard link. Keep the
fixture tree private and stable. This is a regression check for specific
cases, without guarantees against concurrent writers or hostile mounts.

## Interactive pass criteria

After file checks, a blue window opens. Resize it away from its initial
size, then press and release Space with the window focused. Keep it visible.
The program requires both input edges, a resize event, a successful present
with changed logical and pixel dimensions after input, and at least 120
presents. It closes the window after releasing the GPU resources and
checks that the old ID no longer resolves. Check visually that the window
brightens. A successful present alone cannot prove a visible image.

Escape or closing early fails the check. The 30-second deadline starts after
device setup and cannot interrupt a blocked driver. A nonzero result or
missing final success line means the check is incomplete. Report the stage,
SDL driver/version, adapter and exit code. The C probe reports 2 for usage
or version, 3 for window creation, 4 for surface handoff, 5 for an incomplete
run and 1 for a failed GPU check. The shell or PowerShell wrapper may map
these to its own failure status. A loader failure before the SDL version
line warrants checking library architecture, version and location.

## Windows

Follow the [cross-link recipe](README.md#experimental-windows-x64-cross-link).
In a trusted local NTFS directory place `files.exe`, `present.exe`,
`check-windows-files.ps1` and the matching x64 `SDL2.dll` and
`wgpu_native.dll` from the pinned [GNU distribution](reuse.json).
Run in PowerShell with the normal local execution policy.

```powershell
.\check-windows-files.ps1 -Probe .\files.exe -Desktop
```

Omit `-Desktop` for the [file-only test](WINDOWS-FILES.md).
Failure to create either link invalidates that test. Do not relax permissions
or change system policy to get a pass. The optional Blood application
`probe.exe` remains a separate [manual check](README.md#experimental-windows-x64-cross-link).

## Apple Silicon

Use Apple Clang with C2x support, macOS development headers, SDL2.framework
2.32.4 and wgpu-native 29.0.1.1 from the
[Metal build inputs](../rig-view/reuse.json). Set both paths to extracted
directories. The script links against their local paths.

```sh
export SDL_FRAMEWORKS=/path/to/frameworks  # contains SDL2.framework
export WGPU_HOME=/path/to/wgpu-macos-aarch64-release
examples/platform-only/check-desktop.sh --interactive
```

To check only the two executable links from Linux, use the same variables,
Clang 19 and ld64.lld on PATH and run
`ZIG_LIB_DIR=/path/to/zig-0.14.1/lib examples/platform-only/check-desktop.sh --cross-apple`.
This uses Zig's Darwin headers and libSystem stubs. It removes both temporary
binaries without executing them. The separate [Blood app](README.md) uses
an SDL library prefix instead of the framework.

## Linux and Chromium

Set WGPU_HOME to the Linux x86-64 wgpu-native 29.0.1.1 prefix and use
Clang 19 and SDL2 development headers. Run the interactive command above
or use the following from the repository root with Xvfb, xauth, xwininfo,
libXtst, a working Vulkan adapter, Blood 0.0.25, Node, Python and Playwright.

```sh
export CHROMIUM=/path/to/chromium
examples/platform-only/check-desktop.sh --xvfb
examples/platform-only/check-headless.sh --x11
examples/platform-only/transfer/check.sh
```

The first command verifies a missing driver fails before running the
interactive check with generated events on its own Xvfb display. The other
two run the Blood host, browser WASM and local transfer regressions.
Chromium uses local fixtures and cannot validate native surface handoff.
