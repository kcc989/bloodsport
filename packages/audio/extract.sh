#!/bin/sh
set -eu
cd "$(dirname "$0")"
src=${BLOODSHOT_SOURCE:-../../vendor/bloodshot}/src/audio
echo '/// Extracted from Bloodshot (MIT, see LICENSE). Regenerate with extract.sh.'
echo 'namespace bloodsport.audio'
sed -n '5,22p' "$src/audio_analysis.blood"
sed -n '73,86p; /^pub fn mix_region(/,/^}/p' "$src/mix.blood"
