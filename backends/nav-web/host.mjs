import { statusSucceed, exportNavMesh, Detour, NavMeshQuery, Raw } from "recast-navigation";

const adopted = new WeakSet();
// Pass a function so callers can instantiate their own Blood WASM module.
// Each host owns its mesh keys. The app initializes Recast before adoption.
export function navigationHost(memory) {
  const meshes = new Map();
  let next = 1, lastRoute = 0;

  function adopt(mesh) {
    if (adopted.has(mesh)) throw new Error("Mesh already transferred");
    if (next > 0xffffffff) throw new Error("Mesh keys exhausted");
    const query = new NavMeshQuery(mesh, { maxNodes: 16384 });
    const key = next++;
    adopted.add(mesh);
    meshes.set(key, { mesh, query, costs: 0, routes: new Map() });
    return key;
  }

  // One captured set of authored ground flags per mesh. Retire the key
  // and all corridors together after a successful change.
  function areas(key,ptr,n) {
    key >>>= 0;
    const entry=meshes.get(key);
    if (!entry || next>0xffffffff || n<0 || n>63) return 0;
    const closed=new Set(new Uint32Array(memory().buffer,ptr>>>0,n));
    if (closed.size!==n || closed.has(63)) return 0;
    const {mesh}=entry;
    if (!entry.ground) {
      const ground=[];
      for (let i=0;i<mesh.getMaxTiles();i++) {
        const tile=mesh.getTile(i), header=tile.header();
        if (!header) continue;
        const base=mesh.getPolyRefBase(tile);
        for (let j=0;j<header.polyCount();j++) {
          const p=tile.polys(j);
          if (!p.getType()) ground.push({ref:base|j,area:p.areaAndType()&63,flags:p.flags()});
        }
      }
      entry.ground=ground;
      entry.present=new Set(ground.map(p=>p.area));
      entry.closed=new Set();
    }
    for (const id of closed) if (!entry.present.has(id)) return 0;
    function apply(mask) {
      for (const p of entry.ground)
        if (!statusSucceed(mesh.setPolyFlags(p.ref,mask.has(p.area)?0:p.flags))) return false;
      return true;
    }
    if (!apply(closed)) { apply(entry.closed); return 0; }
    entry.closed=closed;
    entry.routes.clear();
    entry.candidates?.clear();
    delete entry.parent;
    meshes.delete(key);
    meshes.set(next,entry);
    return next++;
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

  // The WebIDL API exposes links and their quantized tile limits, without
  // getPolyWallSegments. Reconstruct the wall gaps from those same limits.
  function debug(key, include, exclude, dest, capacity) {
    const entry = meshes.get(key >>> 0);
    if (!entry) return -4;
    const mesh = entry.mesh;
    const pass = flags => (flags & include) && !(flags & exclude);
    const f = new Float32Array(memory().buffer, dest >>> 0, capacity * 8);
    const u = new Uint32Array(f.buffer, f.byteOffset, f.length);
    function collect(write) {
      let n = 0;
      for (let t = 0; t < mesh.getMaxTiles(); ++t) {
        const tile = mesh.getTile(t), header = tile.header();
        if (!header) continue;
        for (let i = 0; i < header.polyCount(); ++i) {
          const p = tile.polys(i);
          if (p.getType() || !pass(p.flags())) continue;
          const tag = mesh.getPolyArea(mesh.getPolyRefBase(tile) | i).area;
          for (let j = 0; j < p.vertCount(); ++j) {
            const a = 3*p.verts(j), b = 3*p.verts((j+1)%p.vertCount());
            function emit(kind, lo, hi) {
              if (write) {
                for (let d = 0; d < 3; d++) {
                  const start = tile.verts(a+d), delta = tile.verts(b+d)-start;
                  f[8*n+d] = start + delta*lo/255;
                  f[8*n+d+3] = start + delta*hi/255;
                }
                u[8*n+6] = kind;
                u[8*n+7] = tag;
              }
              n++;
            }
            const neighbor = p.neis(j);
            if (!(neighbor & 0x8000)) {
              emit(neighbor && pass(tile.polys(neighbor-1).flags()) ? 1 : 0, 0, 255);
            } else {
              const spans = [];
              for (let k = p.firstLink() >>> 0; k !== 0xffffffff;) {
                const link = tile.links(k);
                if (link.edge() === j && link.ref() && pass(mesh.getPolyFlags(link.ref()).flags)) {
                  if (spans.length >= 14) return -3;
                  spans.push([link.bmin(),link.bmax()]);
                }
                k = link.next() >>> 0;
              }
              spans.sort((x,y) => x[0]-y[0]);
              let end = 0;
              for (const [lo,hi] of spans) {
                if (lo > end) emit(0,end,lo);
                emit(1,lo,hi);
                end = Math.max(end,hi);
              }
              if (end < 255) emit(0,end,255);
            }
            if (n > capacity) return -2;
          }
        }
      }
      return n;
    }
    const count = collect(false);
    return count > 0 ? collect(true) : count;
  }

  function search(key, include, exclude, radius, ptr, length, dest, capacity, markPtr, markCount, crossings, costPtr, costCount = 0, replace = 0) {
    const entry = meshes.get(key >>> 0);
    if (!entry) return -4;
    if (replace) {
      const current = entry.routes.get(replace);
      if (!current) return -4;
      if (current.link) return -6;
    } else if ((crossings === "plan" || crossings === "journey") && entry.routes.size >= 256) return -5;
    const { query } = entry;
    query.defaultFilter.includeFlags = include;
    query.defaultFilter.excludeFlags = exclude;
    const detailed = crossings !== undefined;
    if (entry.costs || costCount) {
      const costs = new Float32Array(memory().buffer, costPtr >>> 0, costCount);
      for (let i = 0; i < Math.max(entry.costs, costCount); i++)
        query.defaultFilter.setAreaCost(i, costs[i] ?? 1);
      entry.costs = costCount;
    }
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
    if (crossings === "slide") {
      const goal = { x:input[3], y:input[4], z:input[5] };
      const move = query.moveAlongSurface(a.nearestRef,a.nearestPoint,goal,{ maxVisitedSize:64 });
      if (!move.success || move.status & Detour.DT_BUFFER_TOO_SMALL || !move.visited.length) return -3;
      const hit = query.closestPointOnPoly(move.visited.at(-1),move.resultPosition);
      if (!hit.success) return -3;
      const {x,y,z} = hit.closestPoint;
      output.set([x,y,z]);
      return 1;
    }
    const b = nearest(3);
    if (!b) return 0;
    const corridor = query.findPath(a.nearestRef, b.nearestRef,
      a.nearestPoint, b.nearestPoint, { maxPathPolys: 16384 });
    try {
      const { polys, status } = corridor;
      if (!corridor.success || status & (Detour.DT_BUFFER_TOO_SMALL | Detour.DT_OUT_OF_NODES)) return -3;
      if (!polys.size) return 0;
      const last = polys.get(polys.size - 1);
      const partial = !!(status & Detour.DT_PARTIAL_RESULT) || last !== b.nearestRef;
      if (crossings === "plan" || crossings === "journey") {
        if (partial) return 0;
        if (polys.size>1024 || (!replace && lastRoute===0x7fffffff)) return -3;
        const path = [...polys.getHeapView()];
        const leg = split(entry.mesh,path,b.nearestPoint);
        if (!leg) return -3;
        if (leg.link && crossings === "plan") return 0;
        const id = replace || ++lastRoute;
        entry.routes.set(id,{...leg,transferable:crossings==="plan" && !costCount,pos:a.nearestPoint,goal:b.nearestPoint,include,exclude});
        return id;
      }
      let end = b.nearestPoint;
      if (partial) {
        if (!detailed) return 0;
        const hit = query.closestPointOnPoly(last, end);
        if (!hit.success) return -3;
        end = hit.closestPoint;
      }
      const result = query.findStraightPath(a.nearestPoint, end, polys,
        { maxStraightPathPoints: polys.size + 3, straightPathOptions: crossings ?? 0 });
      try {
        if (!result.success || result.status & (Detour.DT_BUFFER_TOO_SMALL | Detour.DT_PARTIAL_RESULT)) return -3;
        const count = result.straightPathCount;
        if (count * 3 > capacity || (markCount && count * (detailed ? 3 : 1) > markCount)) return -2;
        if (markCount) {
          const marks = new Uint32Array(memory().buffer, markPtr >>> 0, markCount);
          for (let i = 0; i < count; ++i) {
            const link = result.straightPathFlags.get(i) & Detour.DT_STRAIGHTPATH_OFFMESH_CONNECTION;
            const id = link
              ? entry.mesh.getOffMeshConnectionByRef(result.straightPathRefs.get(i)).userId()
              : 0;
            if (detailed) {
              marks[i*3] = result.straightPathFlags.get(i);
              marks[i*3+1] = entry.mesh.getPolyArea(result.straightPathRefs.get(i) || last).area;
              marks[i*3+2] = id;
            } else marks[i] = id;
          }
        }
        for (let i = 0; i < count * 3; ++i) output[i] = result.straightPath.get(i);
        return partial ? -10000-count : count;
      } finally {
        result.straightPath.destroy();
        result.straightPathFlags.destroy();
        result.straightPathRefs.destroy();
      }
    } finally {
      corridor.polys.destroy();
    }
  }

  function plan(key, include, exclude, radius, ptr, length, costPtr, costCount) {
    return search(key,include,exclude,radius,ptr,length,0,0,0,0,"plan",costPtr,costCount);
  }

  function split(mesh,refs,goal) {
    for (let i=0;i<refs.length;i++) {
      const edge=mesh.getOffMeshConnectionByRef(refs[i]);
      if (Raw.isNull(edge.raw)) continue;
      if (!i || i+1>=refs.length || !edge.userId()) return null;
      const endpoints=mesh.getOffMeshConnectionPolyEndPoints(refs[i-1],refs[i]);
      if (!endpoints.success) return null;
      return {path:refs.slice(0,i),end:endpoints.start,arrival:endpoints.end,
        link:edge.userId()>>>0,tail:refs.slice(i+1)};
    }
    return {path:refs,end:goal,arrival:goal,link:0,tail:[]};
  }

  function passage(key,id,ptr) {
    const lane=meshes.get(key>>>0)?.routes.get(id);
    if (!lane) return -4;
    const {end:a,arrival:b}=lane;
    new Float32Array(memory().buffer,ptr>>>0,6).set([a.x,a.y,a.z,b.x,b.y,b.z]);
    new Uint32Array(memory().buffer,(ptr>>>0)+24,2).set([lane.link,lane.path.length]);
    return 1;
  }

  function ack(key,id,link,tolerance) {
    const entry=meshes.get(key>>>0), lane=entry?.routes.get(id);
    if (!lane) return -4;
    if (!link || lane.link!==(link>>>0) || lane.path.length!==1) return 0;
    const {pos:a,end:b}=lane;
    if (Math.hypot(a.x-b.x,a.y-b.y,a.z-b.z)>tolerance) return 0;
    const leg=split(entry.mesh,lane.tail,lane.goal);
    if (!leg) return -3;
    Object.assign(lane,{pos:lane.arrival},leg);
    return 1;
  }

  function follow(key,id,ptr,length,dest,capacity) {
    const entry = meshes.get(key >>> 0);
    const lane = entry?.routes.get(id);
    if (!lane) return -4;
    const query = entry.query;
    let {pos,path} = lane;
    if (length) {
      query.defaultFilter.includeFlags = lane.include;
      query.defaultFilter.excludeFlags = lane.exclude;
      const [x,y,z] = new Float32Array(memory().buffer,ptr >>> 0,3);
      const move = query.moveAlongSurface(path[0],pos,{x,y,z},{maxVisitedSize:64});
      const seen = move.visited;
      if (!move.success || move.status & Detour.DT_BUFFER_TOO_SMALL || !seen.length) return -3;
      // Detour 1.6 dtMergeCorridorStartMoved semantics. Keep the suffix
      // after the furthest common polygon and prepend the return path.
      const shared = path.findLastIndex(ref => seen.includes(ref));
      if (shared < 0) return -3;
      path = seen.slice(seen.indexOf(path[shared])).reverse().concat(path.slice(shared+1));
      if (path.length+lane.tail.length+(lane.link?1:0)>1024) return -3;
      const hit = query.closestPointOnPoly(path[0],move.resultPosition);
      if (!hit.success) return -3;
      pos = hit.closestPoint;
    }
    const result = query.findStraightPath(pos,lane.end,path,{maxStraightPathPoints:path.length+3});
    try {
      const count = result.straightPathCount;
      if (!result.success || !count || result.status & (Detour.DT_BUFFER_TOO_SMALL | Detour.DT_PARTIAL_RESULT)) return -3;
      if (count*3 > capacity) return -2;
      new Float32Array(memory().buffer,dest >>> 0,count*3).set(result.straightPath.getHeapView().subarray(0,count*3));
      lane.pos = pos;
      lane.path = path;
      return count;
    } finally {
      result.straightPath.destroy();
      result.straightPathRefs.destroy();
      result.straightPathFlags.destroy();
    }
  }

  function direct(entry,lane,tiles,checked) {
    if (!lane.transferable || lane.link) return false;
    for (let i=0; i<lane.path.length; i++) {
      const ref=lane.path[i], next=lane.path[i+1];
      // Remember one verified directed edge per polygon for this swap only.
      // Different filters still check flags. A divergent suffix must verify
      // its own portal. Endpoints always go through the funnel below.
      let cell=checked.get(ref);
      if (!cell || (next!==undefined && cell.next!==next)) {
        const {tileIndex,tilePolygonIndex}=entry.mesh.decodePolyId(ref);
        const tile=tiles.get(tileIndex);
        if (!tile) return false;
        const p=tile.polys(tilePolygonIndex);
        if (p.getType()) return false;
        if (next!==undefined) {
          let k=p.firstLink()>>>0;
          while (k!==0xffffffff && tile.links(k).ref()!==next) k=tile.links(k).next()>>>0;
          if (k===0xffffffff) return false;
        }
        cell={flags:p.flags(),next};
        checked.set(ref,cell);
      }
      if (!(cell.flags & lane.include) || cell.flags & lane.exclude) return false;
    }
    const result=entry.query.findStraightPath(lane.pos,lane.end,lane.path,{maxStraightPathPoints:3});
    try {
      return result.success && !(result.status & (Detour.DT_BUFFER_TOO_SMALL | Detour.DT_PARTIAL_RESULT)) &&
        result.straightPathCount>0 && result.straightPathCount<=2;
    } finally {
      result.straightPath.destroy();
      result.straightPathRefs.destroy();
      result.straightPathFlags.destroy();
    }
  }

  function carry(key,parent,id) {
    const entry=meshes.get(key>>>0);
    if (!entry || entry.parent!==(parent>>>0)) return -4;
    const lane=entry.candidates.get(id);
    if (!lane) return 0;
    if (entry.routes.size>=256) return -5;
    if (lastRoute===0x7fffffff) return -3;
    entry.routes.set(++lastRoute,lane);
    entry.candidates.delete(id);
    return lastRoute;
  }

  return {
    adopt,
    // After adoption the host owns cleanup, including a failed portal check.
    discardCandidate(mesh) {
      if (!adopted.has(mesh)) mesh.destroy();
    },
    replaceSelective(key,mesh,cache) {
      const old=meshes.get(key);
      if (!old || old.closed?.size) return 0;
      const tiles=new Map();
      for (const [x,y] of cache.shared(old.mesh,mesh)) {
        const ref=mesh.getTileRefAt(x,y,0);
        if (ref && ref===old.mesh.getTileRefAt(x,y,0))
          tiles.set(mesh.decodePolyId(ref).tileIndex,mesh.getTileAt(x,y,0));
      }
      const fresh=adopt(mesh), entry=meshes.get(fresh);
      try {
        entry.parent=key;
        entry.candidates=new Map();
        const checked=new Map();
        for (const [id,lane] of old.routes)
          if (direct(entry,lane,tiles,checked)) entry.candidates.set(id,lane);
      } catch (error) { release(fresh); throw error; }
      release(key);
      return fresh;
    },
    // Public JS calls require the unsigned key returned by adopt, without
    // truncating arbitrary numbers to valid WASM i32 values.
    replace(key, mesh) {
      if (!meshes.has(key) || meshes.get(key).closed?.size) return 0;
      const fresh = adopt(mesh);
      release(key);
      return fresh;
    },
    snapshot(key) {
      const entry = meshes.get(key);
      return entry && !entry.closed?.size ? exportNavMesh(entry.mesh) : null;
    },
    imports: {
      bs_web_nav_areas: areas, bs_web_nav_carry: carry, bs_web_nav_passage: passage, bs_web_nav_ack: ack,
      bs_web_nav_journey: (key,inc,exc,r,p,n,c,k)=>search(key,inc,exc,r,p,n,0,0,0,0,"journey",c,k),
      bs_web_nav_retarget: (key,id,inc,exc,r,p,n,c,k)=>id>0?search(key,inc,exc,r,p,n,0,0,0,0,"plan",c,k,id):-4,
      bs_web_nav_plan: plan, bs_web_nav_follow: follow,
      bs_web_nav_forget: (key,id)=>meshes.get(key >>> 0)?.routes.delete(id) ? 1 : 0,
      bs_web_nav_debug: debug, bs_web_nav_search: search, bs_web_nav_marked: search,
      bs_web_nav_slide: (...args) => search(...args,0,0,"slide"),
      bs_web_nav_detail: search, bs_web_nav_release: release,
    },
    closeAll() { for (const key of meshes.keys()) release(key); },
  };
}
