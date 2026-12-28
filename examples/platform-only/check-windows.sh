#!/usr/bin/env bash
# Linux cross-link experiment only. See README for inputs and Windows smoke steps.
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
out=$root/target/platform-win64
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
zig=$(command -v "${ZIG:-zig}")
cc=$(command -v "${CC:-clang}")
sdl=$(realpath "${SDL_WIN:?Set SDL_WIN to the SDL2 x86_64-w64-mingw32 prefix}")
: "${WGPU_HOME:?Set WGPU_HOME to the prefix from scripts/bgpu.sh}"
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
blood=$(realpath "$blood")
export BLOOD=$blood
ziglib=${ZIG_LIB_DIR:-$(dirname "$(realpath "$zig")")/lib}
sync=$ziglib/libc/mingw/lib-common/api-ms-win-core-synch-l1-2-0.def
test -f "$sync"
test -f "$sdl/lib/libSDL2.dll.a"
mkdir -p "$out"
cp -R packages/{platform,input} backends/platform-native examples/platform-only "$work/"
cd "$work"
echo 'Workspace { toolchain: "0.0.25", members: ["platform","input","platform-native","platform-only"] }' >workspace.blood
"$blood" check
"$blood" build platform_only.main --target windows-x64 --emit ir -o ir
grep -Fx 'target: x86_64-pc-windows-msvc' ir/MANIFEST.txt
# Blood emits Windows x64 MSVC IR. Retarget code generation to the MinGW
# runtime so stack probes and CRT startup match the cross-linker.
unset C_INCLUDE_PATH LIBRARY_PATH CPATH
compile() {
    printf '%s\0' "$1"/*.ll | xargs -0 -P "$(nproc)" -I{} "$cc" --no-default-config --target=x86_64-w64-windows-gnu \
        -Wno-override-module -O2 -c {} -o {}.obj
}
compile ir
bash "$root/backends/gfx-native/build.sh" --ir windows-x64 present-ir present.main "$root"/packages/{gfx,input,platform} \
    platform-native "$root/backends/gfx-window" platform-only/present
grep -Fx 'target: x86_64-pc-windows-msvc' present-ir/MANIFEST.txt
compile present-ir
"$zig" dlltool -m i386:x86-64 -d "$sync" -l sync.lib
flags=(-target x86_64-windows-gnu -O2 -std=c23 -Wall -Werror -I"$sdl/include" -Iplatform-native)
"$zig" cc "${flags[@]}" -c platform-native/window.c -o window.obj
"$zig" cc "${flags[@]}" -c platform-native/files.c -o files.obj
"$zig" cc "${flags[@]}" platform-only/tests/windows_files.c files.obj -o "$out/files.exe"
file "$out/files.exe"
objdump -p "$out/files.exe" > "$out/files.exe.imports"
for symbol in GetFileInformationByHandle MultiByteToWideChar SetFilePointerEx ReadFile DuplicateHandle; do
    grep -wq "$symbol" "$out/files.exe.imports"
done
"$zig" cc -target x86_64-windows-gnu ir/*.ll.obj window.obj files.obj "$sdl/lib/libSDL2.dll.a" \
    -lws2_32 sync.lib -o "$out/probe.exe"
"$zig" cc -target x86_64-windows-gnu present-ir/*.ll.obj window.obj files.obj "$sdl/lib/libSDL2.dll.a" \
    -lws2_32 sync.lib -o "$out/present.exe"
for exe in "$out"/{probe,present}.exe; do
    file "$exe"
    objdump -p "$exe" > "$exe.imports"
    grep -E 'DLL Name: ' "$exe.imports"
    grep -Fiq 'DLL Name: SDL2.dll' "$exe.imports"
done
for symbol in SDL_CreateWindow SDL_SetMainReady SDL_PollEvent; do
    grep -wq "$symbol" "$out/probe.exe.imports"
done
for symbol in SDL_GetWindowWMInfo SDL_GetWindowSizeInPixels LoadLibraryExW GetProcAddress; do
    grep -wq "$symbol" "$out/present.exe.imports"
done
