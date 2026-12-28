#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
"${BLOOD:-.tools/blood/blood}" bench -k box_pick --samples 10
