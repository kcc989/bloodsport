# Copy the game and its packages to a separate workspace. Use: source stage.sh
stage=$(mktemp -d)
trap 'rm -rf "$stage"' EXIT
mkdir "$stage/app"
cp examples/topple/*.blood "$stage/app/"
cp examples/topple/package.web "$stage/app/package.blood"
for pkg in gfx input math physics; do
    mkdir "$stage/$pkg"
    cp packages/"$pkg"/*.blood "$stage/$pkg/"
done
echo 'Workspace { toolchain: "0.0.25", members: ["gfx","input","math","physics","app"] }' > "$stage/workspace.blood"
