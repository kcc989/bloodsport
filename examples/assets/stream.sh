#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
root=$PWD
blood=${BLOOD:-$root/.tools/blood/blood}
if [[ ! -x $blood ]]; then blood=$(command -v blood); fi
export BLOOD=$(realpath "$blood")
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
cp -R packages/{platform,assets,gfx,animation} backends/bloodshot-core "$work/"
mkdir "$work/files" "$work/app"
# Link only the file service. The platform window service requires SDL.
cp backends/platform-native/{files.blood,files.c,files.h,project_read.h,BLOODSHOT-LICENSE} "$work/files"
cp examples/skin/frame.blood examples/assets/stream/main.blood "$work/app"
cd "$work"
echo 'Workspace {toolchain:"0.0.25",members:["platform","assets","gfx","animation","bloodshot-core","files","app"]}' > workspace.blood
echo 'Package { name:"platform_native",deps:[Dep {name:"platform"}],
 ffi:Ffi { symbols:["bs_files_*"], linux:Link { c_sources:["files.c"], libs:["pthread"] } } }' > files/package.blood
echo 'Package { name:"skin_demo",entry:"skin_demo.main",caps:[.Fs,.Clock,.Stdio],
 deps:[Dep {name:"platform_native",allow_ffi:true}, Dep {name:"assets"}, Dep {name:"gfx"},
 Dep {name:"bloodshot"}, Dep {name:"animation"}] }' > app/package.blood
"$BLOOD" check
"$BLOOD" test
"$BLOOD" build skin_demo.main -o sample
python3 "$root/examples/skin/fixture.py" input.glb
python3 - <<'PY'
from PIL import Image
im = Image.new("RGBA",(64,1))
im.putdata([(18,74,91,255) if i%4 == 0 else (73,220,196,255) for i in range(64)])
im.save("color.png")
PY
python3 "$root/examples/assets/cook.py" input.glb web --node 0 --clip 0 --texture color.png --zlib
# The WASM consumer shares pack_frame with the native app and has no native dependencies.
mv app/main.blood native.blood
cp "$root/examples/assets/stream/web.blood" app/
echo 'Package { name:"skin_demo",ffi:Ffi {symbols:["draw_cooked"]},
 deps:[Dep {name:"assets"}, Dep {name:"gfx"}, Dep {name:"bloodshot"}, Dep {name:"animation"}] }' > app/package.blood
echo 'Workspace {toolchain:"0.0.25",members:["assets","gfx","animation","bloodshot-core","app"]}' > workspace.blood
"$BLOOD" build skin_demo --target wasm32-unknown-unknown --emit cdylib -o web/scene.wasm
cp "$root"/backends/gfx-web/mesh.{js,wgsl} "$root/backends/platform-web/host.js" "$root"/examples/assets/stream/*.js web/
cd web
python3 "$root/examples/assets/stream/check.py"
