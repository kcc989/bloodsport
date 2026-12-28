#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"
(cd sdk && sha256sum --quiet -c SHA256SUMS)
# Keep generated native libraries outside the audited kit.
stage=$(mktemp -d)
trap 'rm -rf -- "$stage"' EXIT
cp -R app workspace.blood sdk "$stage/"
(cd "$stage" && blood check && blood test && blood build causeway --emit cdylib --emit-header causeway.h -o causeway.so)
cp "$stage"/causeway.{h,so} .
