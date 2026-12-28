#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
backend=backends/physics-rapier
pkg=packages/physics
demo=examples/physics
export CARGO_TARGET_DIR="$PWD/$backend/target"
out=$CARGO_TARGET_DIR/release
cargo build --locked --release --manifest-path "$backend/Cargo.toml"
cargo test --locked --release --manifest-path "$backend/Cargo.toml" -- --nocapture --test-threads=1
mkdir -p "$pkg/native"
cp "$out/libbloodsport_rapier.a" "$pkg/native/"

# Test an independent consumer, including the dependency's FFI grant.
stage=$(mktemp -d "$CARGO_TARGET_DIR/drop.XXXXXXXX")
trap 'rm -rf -- "$stage"' EXIT
mkdir -p "$stage/$pkg/native" "$stage/$demo"
cp "$pkg/"*.blood "$stage/$pkg/"
cp "$pkg/native/libbloodsport_rapier.a" "$stage/$pkg/native/"
cp "$demo/"*.blood "$stage/$demo/"
echo 'Workspace { members: ["examples/physics", "packages/physics"] }' > "$stage/workspace.blood"
(
  cd "$stage"
  blood check
  blood test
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
python3 "$demo/network.py" "$stage/drop.so" "$CARGO_TARGET_DIR/network.json"
python3 "$demo/timeline.py" "$stage/drop.so"
python3 "$demo/disk_test.py" "$stage/drop.so"
mkdir -p "$CARGO_TARGET_DIR/sandbox"
cp "$stage/drop.so" "$CARGO_TARGET_DIR/sandbox/"
python3 "$demo/lab.py" "$stage/drop.so" "$CARGO_TARGET_DIR/sandbox/lab.json"
printf "1\n60 0 0.75 0.4\nquit\n" | python3 "$demo/lab.py" > "$stage/deck.txt"
grep -q "z -1.99" "$stage/deck.txt"
python3 -B "$demo/graph_test.py" "$stage/drop.so" "$CARGO_TARGET_DIR/sandbox"
python3 -B "$demo/radial.py" "$CARGO_TARGET_DIR/sandbox/drop.so"
python3 -B "$demo/recipe.py" "$CARGO_TARGET_DIR/sandbox/drop.so"
python3 -B "$demo/stream.py" "$CARGO_TARGET_DIR/sandbox/drop.so"
printf "inspect 0\ninspect 1\nquit\n" | python3 "$demo/sandbox.py" "$CARGO_TARGET_DIR/sandbox/radial.bpsc" > "$stage/radial.txt"
grep -q "rest 2.500 m" "$stage/radial.txt"
grep -q "maximum 2.550 m" "$stage/radial.txt"
printf "force 2 4 0.25\ntorque 2 0.5\nloads 2\nstep 1\nclear 2\nloads 2\nstep 15\npush 2 0.05 0 0\nstep 15\nreset\nquit\n" | python3 "$demo/sandbox.py" > "$stage/play.txt"
grep -q "Force X 4.000 N · Torque Z -0.500" "$stage/play.txt"
grep -q "Force X 0.000 N · Torque Z 0.000" "$stage/play.txt"
printf "inspect 1\nmotor 0 -1.2\nstep 12\ninspect 0\noff 0\ninspect 0\nquit\n" | python3 "$demo/sandbox.py" "$CARGO_TARGET_DIR/sandbox/mechanism.bpsc" > "$stage/motor.txt"
grep -q "Slider .*position 1.50 m" "$stage/motor.txt"
grep -q "Hinge .*speed -1.20 rad/s" "$stage/motor.txt"
grep -q "Hinge .*motor off" "$stage/motor.txt"
cp "$demo/bench.blood.in" "$stage/$demo/main.blood"
(cd "$stage" && blood build drop_demo.main -o bench)
python3 "$demo/benchmark.py" "$stage/bench"
cp "$demo/main.blood" "$stage/$demo/main.blood"
if [[ ${1:-} == --web ]]; then
  cargo build --release --locked --target wasm32-unknown-unknown --manifest-path "$backend/Cargo.toml"
  cp "$demo/package.web" "$stage/$demo/package.blood"
  mkdir -p "$CARGO_TARGET_DIR/web"
  cp "$stage/query.bin" "$stage/articulated.bin" "$CARGO_TARGET_DIR/web/"
  cp "$demo/index.html" "$CARGO_TARGET_DIR/web/"
  cp "$demo/network.html" "$CARGO_TARGET_DIR/web/"
  cp "$demo/timeline.html" "$CARGO_TARGET_DIR/web/"
  cp "$demo/table.html" "$CARGO_TARGET_DIR/web/"
  cp "$demo/lab.html" "$CARGO_TARGET_DIR/sandbox/lab.json" "$CARGO_TARGET_DIR/sandbox/slide.bin" "$CARGO_TARGET_DIR/web/"
  cp "$demo/sandbox.html" "$CARGO_TARGET_DIR/sandbox/"*.bpsc "$CARGO_TARGET_DIR/sandbox/mechanism.checks" "$CARGO_TARGET_DIR/web/"
  python3 "$demo/scene_test.py" "$stage/drop.so" "$CARGO_TARGET_DIR/web"
  cp "$CARGO_TARGET_DIR/wasm32-unknown-unknown/release/bloodsport_rapier.wasm" "$CARGO_TARGET_DIR/web/solver.wasm"
  (cd "$stage" && blood build drop_demo --target wasm32-unknown-unknown --emit cdylib -o "$CARGO_TARGET_DIR/web/drop.wasm")
  python3 "$demo/disk_test.py" "$CARGO_TARGET_DIR/web"
  python3 "$demo/compare.py" "$stage/drop.so" "$CARGO_TARGET_DIR/web"
  cp "$demo/profile.blood.in" "$stage/$demo/profile.blood"
  sed -i 's/"sample_rig"/"sample_rig", "profile_scene", "profile_mark"/' "$stage/$demo/package.blood"
  (cd "$stage" && blood build drop_demo --target wasm32-unknown-unknown --emit cdylib -o "$CARGO_TARGET_DIR/web/profile.wasm")
  echo "Serve $CARGO_TARGET_DIR/web over HTTP"
fi
