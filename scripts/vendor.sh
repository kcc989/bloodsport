#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
lock=vendor/bloodshot.lock
tmp=$(mktemp -d)
trap 'rm -rf "$tmp"' EXIT
if [[ ${1:-} == --refresh ]]; then
    revision=$(sed -n 's/^revision=//p' "$lock")
    git init -q "$tmp/repo"
    git -C "$tmp/repo" fetch --depth=1 "$(sed -n 's/^source=//p' "$lock")" "$revision"
    git -C "$tmp/repo" archive "$revision" LICENSE THIRD-PARTY-NOTICES.md src workspace.blood scripts/BLOOD_SHA |
        tar xf - -C vendor/bloodshot
fi
(cd vendor/bloodshot && shasum -a 256 -c ../bloodshot.sha256 > "$tmp/check")
(cd vendor/bloodshot && find . -type f | LC_ALL=C sort) > "$tmp/files"
cut -c67- vendor/bloodshot.sha256 > "$tmp/expected"
cmp "$tmp/files" "$tmp/expected"
cp vendor/bloodshot/src/core/math/{scalar,rational}.blood "$tmp"
patch -d "$tmp" -p1 < vendor/patches/scalar.patch
for file in scalar rational; do
    if [[ ${1:-} == --refresh ]]; then
        cp "$tmp/$file.blood" backends/bloodshot-core/
    fi
    cmp "$tmp/$file.blood" "backends/bloodshot-core/$file.blood"
done
