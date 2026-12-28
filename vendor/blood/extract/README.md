# Audio extraction inputs

These two unmodified files are from [Blood 0.0.25](https://github.com/anomalyco/blood/tree/427981f4d5a53da52eaa1f70b75170bd23c2de46/pkg/audio).
See the [license](../LICENSE), [notices](../THIRD-PARTY-NOTICES.md) and
[reuse record](../../../packages/audio/reuse.json).

The source paths mirror upstream under this directory. They stay outside
the buildable audio package and SDK archives. The default check sets
`BLOOD_SOURCE` here when running the ring and curve extractors. Each checks
the upstream SHA-256 before emitting code for byte comparison with the
SDK copy. Reproduce from the repository root with the following commands.

```sh
BLOOD_SOURCE="$PWD/vendor/blood/extract" packages/audio/extract-ring.sh | cmp - packages/audio/ring.blood
BLOOD_SOURCE="$PWD/vendor/blood/extract" packages/audio/extract-curve.sh | cmp - packages/audio/curve.blood
```
