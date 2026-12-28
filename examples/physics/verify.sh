#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
pkg=packages/physics
demo=examples/physics
export PATH="$PWD/.tools/blood:$PATH"
out=$PWD/target/physics
mkdir -p "$out"

# Test an independent consumer.
stage=$(mktemp -d "$out/drop.XXXXXXXX")
[[ -n ${KEEP:-} ]] || trap 'rm -rf -- "$stage"' EXIT
mkdir -p "$stage/$pkg" "$stage/$demo"
cp "$pkg/"*.blood "$stage/$pkg/"
cp -R packages/bbox3d "$stage/packages/"
cp "$demo/"*.blood "$stage/$demo/"
echo 'Workspace { members: ["examples/physics", "packages/physics", "packages/bbox3d"] }' > "$stage/workspace.blood"
(
  cd "$stage"
  blood check
  blood test examples/physics packages/physics
  blood build drop_demo.main -o drop
  ./drop
  blood build drop_demo --emit cdylib -o drop.so
  echo "Native drop and 10000 paired replay steps passed"
)
python3 "$demo/query_replay.py" "$stage/drop.so" "$stage"
python3 "$demo/articulated.py" "$stage/drop.so" "$stage/articulated.bin"
python3 "$demo/ballast.py" "$stage/drop.so"
python3 "$demo/clearance.py" "$stage/drop.so"
python3 "$demo/compound.py" "$stage/drop.so"
python3 "$demo/inertia.py" "$stage/drop.so"
python3 "$demo/spring.py" "$stage/drop.so"
python3 "$demo/rope.py" "$stage/drop.so"
python3 "$demo/network.py" "$stage/drop.so" "$out/network.json"
python3 "$demo/timeline.py" "$stage/drop.so"
python3 "$demo/disk_test.py" "$stage/drop.so"
mkdir -p "$out/sandbox"
cp "$stage/drop.so" "$out/sandbox/"
python3 "$demo/lab.py" "$stage/drop.so" "$out/sandbox/lab.json"
printf "1\n60 0 0.75 0.4\nquit\n" | python3 "$demo/lab.py" > "$stage/deck.txt"
grep -q "z -1.99" "$stage/deck.txt"
python3 -B "$demo/graph_test.py" "$stage/drop.so" "$out/sandbox"
python3 -B "$demo/radial.py" "$out/sandbox/drop.so"
python3 -B "$demo/recipe.py" "$out/sandbox/drop.so"
python3 -B "$demo/stream.py" "$out/sandbox/drop.so"
printf "inspect 0\ninspect 1\nquit\n" | python3 "$demo/sandbox.py" "$out/sandbox/radial.bpsc" > "$stage/radial.txt"
grep -q "rest 2.500 m" "$stage/radial.txt"
grep -q "maximum 2.550 m" "$stage/radial.txt"
printf "force 2 4 0.25\ntorque 2 0.5\nloads 2\nstep 1\nclear 2\nloads 2\nstep 15\npush 2 0.05 0 0\nstep 15\nreset\nquit\n" | python3 "$demo/sandbox.py" > "$stage/play.txt"
grep -q "Force X 4.000 N · Torque Z -0.500" "$stage/play.txt"
grep -q "Force X 0.000 N · Torque Z 0.000" "$stage/play.txt"
printf "inspect 1\nmotor 0 -1.2\nstep 12\ninspect 0\noff 0\ninspect 0\nquit\n" | python3 "$demo/sandbox.py" "$out/sandbox/mechanism.bpsc" > "$stage/motor.txt"
grep -q "Slider .*position 1.50 m" "$stage/motor.txt"
grep -q "Hinge .*speed -1.20 rad/s" "$stage/motor.txt"
grep -q "Hinge .*motor off" "$stage/motor.txt"
cp "$demo/bench.blood.in" "$stage/$demo/main.blood"
(cd "$stage" && blood build drop_demo.main -o bench)
python3 "$demo/benchmark.py" "$stage/bench"
cp "$demo/main.blood" "$stage/$demo/main.blood"
if [[ ${1:-} == --web ]]; then
  mkdir -p "$out/web"
  cp "$stage/query.bin" "$stage/articulated.bin" "$out/web/"
  cp "$demo/index.html" "$out/web/"
  cp "$demo/network.html" "$out/web/"
  cp "$demo/timeline.html" "$out/web/"
  cp "$demo/table.html" "$out/web/"
  cp "$demo/lab.html" "$out/sandbox/lab.json" "$out/sandbox/slide.bin" "$out/web/"
  cp "$demo/sandbox.html" "$out/sandbox/"*.bpsc "$out/sandbox/mechanism.checks" "$out/web/"
  python3 "$demo/scene_test.py" "$stage/drop.so" "$out/web"
  (cd "$stage" && blood build drop_demo --target wasm32-unknown-unknown --emit cdylib -o "$out/web/drop.wasm")
  python3 "$demo/disk_test.py" "$out/web"
  python3 "$demo/compare.py" "$stage/drop.so" "$out/web"
  cp "$demo/profile.blood.in" "$stage/$demo/profile.blood"
  # The page gives the clock.
  python3 - "$stage/$demo/package.blood" <<'PY'
import pathlib, sys
path = pathlib.Path(sys.argv[1])
text = path.read_text().replace('"sample_rig"', '"sample_rig", "profile_scene", "profile_mark"')
path.write_text(text.replace("Ffi { ", 'Ffi { common: Link { ld_flags: ["--allow-undefined"] }, ', 1))
PY
  (cd "$stage" && blood build drop_demo --target wasm32-unknown-unknown --emit cdylib -o "$out/web/profile.wasm")
  echo "Serve $out/web over HTTP"
fi
