import { exportNavMesh, Detour, NavMeshQuery, Raw } from "recast-navigation";

const adopted = new WeakSet();
// Pass a function so callers can instantiate their own Blood WASM module.
// Each host owns its mesh keys. The app initializes Recast before adoption.
export function navigationHost(memory) {
  const meshes = new Map();
  let next = 1;

  function adopt(mesh) {
    if (adopted.has(mesh)) throw new Error("Mesh already transferred");
    if (next > 0xffffffff) throw new Error("Mesh keys exhausted");
    const query = new NavMeshQuery(mesh, { maxNodes: 4096 });
    const key = next++;
    adopted.add(mesh);
    meshes.set(key, { mesh, query });
    return key;
  }

  function release(key) {
    const entry = meshes.get(key >>> 0);
    if (!entry) return 0;
    meshes.delete(key >>> 0);
    entry.query.destroy();
    // 0.44.0 destroy() frees dtNavMeshQuery, leaving its WebIDL wrapper.
    Raw.destroy(entry.query.raw);
    Raw.destroy(entry.query.defaultFilter.raw);
    entry.mesh.destroy();
    return 1;
  }

  function search(key, include, exclude, radius, ptr, length, dest, capacity, markPtr, markCount) {
    const entry = meshes.get(key >>> 0);
    if (!entry) return -4;
    const { query } = entry;
    query.defaultFilter.includeFlags = include;
    query.defaultFilter.excludeFlags = exclude;
    const input = new Float32Array(memory().buffer, ptr >>> 0, length);
    function nearest(i) {
      const point = { x: input[i], y: input[i + 1], z: input[i + 2] };
      const hit = query.findNearestPoly(point, {
        halfExtents: { x: radius, y: radius, z: radius },
      });
      if (!hit.success || !hit.nearestRef) return null;
      const { x, y, z } = hit.nearestPoint;
      return Math.hypot(x - point.x, y - point.y, z - point.z) <= radius ? hit : null;
    }

    const a = nearest(0);
    if (!a) return 0;
    const output = new Float32Array(memory().buffer, dest >>> 0, capacity);
    if (length === 3) {
      if (capacity < 3) return -2;
      const { x, y, z } = a.nearestPoint;
      output.set([x, y, z]);
      return 1;
    }
    const b = nearest(3);
    if (!b) return 0;
    const corridor = query.findPath(a.nearestRef, b.nearestRef,
      a.nearestPoint, b.nearestPoint, { maxPathPolys: 4096 });
    try {
      const { polys, status } = corridor;
      if (!corridor.success || status & (Detour.DT_BUFFER_TOO_SMALL | Detour.DT_OUT_OF_NODES)) return -3;
      if (!polys.size || status & Detour.DT_PARTIAL_RESULT || polys.get(polys.size - 1) !== b.nearestRef) return 0;
      const result = query.findStraightPath(a.nearestPoint, b.nearestPoint, polys,
        { maxStraightPathPoints: polys.size + 3 });
      try {
        if (!result.success || result.status & (Detour.DT_BUFFER_TOO_SMALL | Detour.DT_PARTIAL_RESULT)) return -3;
        const count = result.straightPathCount;
        if (count * 3 > capacity || (markCount && count > markCount)) return -2;
        if (markCount) {
          const marks = new Uint32Array(memory().buffer, markPtr >>> 0, markCount);
          for (let i = 0; i < count; ++i) {
            const link = result.straightPathFlags.get(i) & Detour.DT_STRAIGHTPATH_OFFMESH_CONNECTION;
            marks[i] = link
              ? entry.mesh.getOffMeshConnectionByRef(result.straightPathRefs.get(i)).userId()
              : 0;
          }
        }
        for (let i = 0; i < count * 3; ++i) output[i] = result.straightPath.get(i);
        return count;
      } finally {
        result.straightPath.destroy();
        result.straightPathFlags.destroy();
        result.straightPathRefs.destroy();
      }
    } finally {
      corridor.polys.destroy();
    }
  }

  return {
    adopt,
    // Public JS calls require the unsigned key returned by adopt, without
    // truncating arbitrary numbers to valid WASM i32 values.
    replace(key, mesh) {
      if (!meshes.has(key)) return 0;
      const fresh = adopt(mesh);
      release(key);
      return fresh;
    },
    snapshot(key) {
      const entry = meshes.get(key);
      return entry ? exportNavMesh(entry.mesh) : null;
    },
    imports: { bs_web_nav_search: search, bs_web_nav_marked: search, bs_web_nav_release: release },
    closeAll() { for (const key of meshes.keys()) release(key); },
  };
}
