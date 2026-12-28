#!/bin/sh
set -eu
rev=427981f4d5a53da52eaa1f70b75170bd23c2de46
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
if [ -n "${BLOOD_SOURCE:-}" ]; then
    cp "$BLOOD_SOURCE/pkg/audio/core/ring.blood" "$work/ring.blood"
else
    curl --retry 2 -fsSL "https://raw.githubusercontent.com/anomalyco/blood/$rev/pkg/audio/core/ring.blood" -o "$work/ring.blood"
fi
cd "$work"
echo '54fb3607ad73bac31c71e527da094eb2678a91872d75d347f5e905a207635921  ring.blood' | shasum -a 256 -c - >&2
echo '/// Blood v0.0.25 pkg/audio/core/ring.blood, MIT. Only namespace changed.'
sed 's/^namespace audio$/namespace bloodsport.audio.pcm/' ring.blood
