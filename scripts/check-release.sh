#!/usr/bin/env bash
# Use a release archive as a developer without a checkout: unpack it, create projects, build and run them.
set -euo pipefail
if [[ $# != 1 ]]; then
    echo "usage: scripts/check-release.sh ARCHIVE" >&2
    exit 2
fi
folder=$(cd "$(dirname "$1")" && pwd)
name=$(basename "$1" .tar.gz)
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT

(cd "$folder" && shasum -a 256 -c "$name.tar.gz.sha256")
tar xzf "$folder/$name.tar.gz" -C "$work"
sdk=$work/$name
# No step can use Git or a Blood from outside the release.
mkdir "$work/guard"
printf '#!/bin/sh\necho "the release used Git" >&2\nexit 1\n' > "$work/guard/git"
chmod +x "$work/guard/git"
"$sdk/scripts/bootstrap.sh"
export PATH="$work/guard:$sdk/.tools/blood:$sdk/tools/cli:$PATH"
[[ $(command -v blood) == "$sdk/.tools/blood/blood" ]]

for file in LICENSE README.md VERSION kit.tar.gz packages/{bbox3d,bnav}/{LICENSE,THIRD-PARTY-NOTICES.md} \
    packages/audio/LICENSE vendor/{blood,bloodshot}/{LICENSE,THIRD-PARTY-NOTICES.md}; do
    [[ -s $sdk/$file ]] || { echo "the release has no $file" >&2; exit 1; }
done
cd "$work"
bloodsport describe > /dev/null
try_template() {
    bloodsport new "kit-$1" --template "$1" --kit "$sdk/kit.tar.gz" > /dev/null
    cmp "$sdk/LICENSE" "kit-$1/sdk/LICENSE"
    bloodsport check --project "kit-$1"
    bloodsport new "copy-$1" --template "$1" > /dev/null
    cmp "$sdk/LICENSE" "copy-$1/BLOODSPORT-LICENSE"
    bloodsport check --project "copy-$1"
    echo "$1: ok"
}
jobs=()
for template in minimal observable decisions rail graphics physics; do
    # In a job of its own, so that a failed step ends it.
    (set -e; try_template "$template") > "$template.log" 2>&1 &
    jobs+=("$template:$!")
done
failed=0
for job in "${jobs[@]}"; do
    wait "${job#*:}" || failed=1
    cat "${job%%:*}.log"
done
[[ $failed == 0 ]] || { echo "a template failed" >&2; exit 1; }
[[ $(cd kit-minimal && blood run starter.main) == ticks=2 ]]
bloodsport build --project kit-physics --target web --output site
[[ -s site/index.html && -s site/LICENSE && -s site/BLOODSPORT-LICENSE ]]
bloodsport kit copied.tar.gz
cmp copied.tar.gz "$sdk/kit.tar.gz"
bloodsport kit copied.tar.gz --install installed --package physics > /dev/null
(cd installed && shasum -a 256 -c SHA256SUMS > /dev/null)
echo "Release $(cat "$sdk/VERSION") works without a checkout"
