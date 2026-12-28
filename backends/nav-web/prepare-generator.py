"""Stage a private copy of pinned recast-navigation-js with the blocker hook."""
import hashlib
from pathlib import Path

source = Path("node_modules/@recast-navigation/generators/dist/index.mjs").read_bytes()
if hashlib.sha256(source).hexdigest() != "e28fd815e0b9a3dfbc31144aaecb45ccffe09e2512db0fc00f94a0d6d16d0aa6":
    raise SystemExit("Unexpected Recast generator version")
text = source.decode()
call = "generateTileNavMeshData(verticesArray, trianglesArray, rcConfig, chunkyTriMesh, tile, generatorOptions, keepIntermediates, buildContext)"
edits = [
    ("const result = " + call + ";",
     "const build = () => " + call + ";\n      const result = generatorConfig.buildTile ? generatorConfig.buildTile(tile, build) : build();"),
    ("        if (statusFailed(addTileResult.status)) {",
     """        if (!statusFailed(addTileResult.status)) {
          // Detour now owns the bytes. Release just the WebIDL wrapper.
          result.data.raw.isView = true;
          Raw.destroy(result.data.raw);
        } else {"""),
    ("offMeshConnections: generatorConfig.offMeshConnections,",
     "blockers: generatorConfig.blockers, offMeshConnections: generatorConfig.offMeshConnections,"),
    ("  if (!erodeWalkableArea(buildContext, tileConfig.walkableRadius, compactHeightfield)) {",
     """  for (const box of options.blockers ?? [])
    markBoxArea(buildContext, box.low, box.high, 0, compactHeightfield);
  if (!erodeWalkableArea(buildContext, tileConfig.walkableRadius, compactHeightfield)) {"""),
    ("      if (result.success && result.data) {",
     """      if (!result.success) return fail(result.error);
      if (result.data) {"""),
    ("          result.data.destroy();",
     """          result.data.destroy();
          return fail("Detour rejected recipe tile");"""),
]
for before, after in edits:
    if text.count(before) != 1:
        raise SystemExit("Ambiguous integration location " + before)
    text = text.replace(before, after)
notice = Path("node_modules/@recast-navigation/generators/LICENSE").read_text()
Path("recipe-generator.mjs").write_text(
    "/*\n" + notice + "\n*/\n" +
    "// Modified recast-navigation-js 0.44.0 generator, MIT. See prepare-generator.py.\n"
    "import { markBoxArea } from '@recast-navigation/core';\n" + text)
