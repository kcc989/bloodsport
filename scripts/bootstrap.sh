#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
version=$(sed -n 's/^sdk_blood=//p' vendor/bloodshot.lock)
case "$(uname -sm)" in
    "Linux x86_64") platform=linux-x86_64 ;;
    "Linux aarch64") platform=linux-arm64 ;;
    "Darwin arm64") platform=macos-arm64 ;;
    *) echo "Unsupported Blood bootstrap platform" >&2; exit 1 ;;
esac
archive=blood-$version-$platform.tar.gz
mkdir -p .tools/blood
cd .tools/blood
if [[ ! -f $archive ]]; then
    url=https://github.com/anomalyco/blood/releases/download/v$version/$archive
    curl -fsSL --connect-timeout 15 --max-time 120 --retry 1 "$url" -o "$archive.part" ||
        gh release download "v$version" -R anomalyco/blood -p "$archive" -O "$archive.part" --clobber
    mv "$archive.part" "$archive"
fi
grep -F "  $archive" ../../vendor/blood.sha256 | shasum -a 256 -c -
tar xzf "$archive"
./blood --version
