#!/bin/sh
set -eu
rev=427981f4d5a53da52eaa1f70b75170bd23c2de46
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
if [ -n "${BLOOD_SOURCE:-}" ]; then
    cp "$BLOOD_SOURCE/pkg/audio/dsp/automation.blood" "$work/automation.blood"
else
    curl --retry 2 -fsSL "https://raw.githubusercontent.com/anomalyco/blood/$rev/pkg/audio/dsp/automation.blood" -o "$work/automation.blood"
fi
cd "$work"
echo '1c0f75355a5e04e316fed2f46c2751db7cd8f9cb9296b5a4c46ec8dffb7e1072  automation.blood' | shasum -a 256 -c - >&2
echo '/// Blood v0.0.25 pkg/audio/dsp/automation.blood, MIT. See extract-curve.sh.'
echo 'namespace bloodsport.audio'
echo '@derive(Eq, Show, Copy)'
sed -n '/^pub enum AutoCurve {/,/^}/p; /^priv fn auto_shape(/,/^}/p' automation.blood |
    sed 's/clamp_f32(/audio.clamp_f32(/g;s/fast_exp2(/audio.fast_exp2(/g'
