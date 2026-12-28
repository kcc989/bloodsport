// Read the native BSN1/BSN2 geometry recipe. Never deserialize native Detour bytes.
import { UnsignedCharArray } from "recast-navigation";
import { generateTiledNavMesh } from "./recipe-generator.mjs";

function requireValid(ok) {
  if (!ok) throw new RangeError("Invalid BSN1/BSN2 navigation recipe");
}

export function bakeRecipe(bytes) { return bake(bytes, null); }

// One cache per caller. Keep a single immutable source prefix and pristine
// pre-link bytes for each tile. The caller owns all returned Detour meshes.
export function recipeCache() {
  const state = { prefix: null, tiles: new Map(), rasterized: 0 };
  let lineage = new WeakMap();
  let live = null;
  function remember(mesh,tiles) {
    lineage.set(mesh,new Map([...tiles].map(([k,v]) => [k,v.token])));
  }
  function shared(previous,next) {
    const a=lineage.get(previous), b=lineage.get(next);
    if (!a || !b) return [];
    return [...a.keys()].filter(k => a.get(k) === b.get(k)).map(k => k.split(",").map(Number));
  }
  return Object.freeze({
    bake(bytes, budget = 64) {
      const mesh = bake(bytes, state, budget);
      live = null;
      // Keep provenance without retaining previous generations of tile data.
      remember(mesh,state.tiles);
      return mesh;
    },
    // Build against a scratch cache. Publish bytes and mesh together.
    // One caller-owned cache per stream. A failed update keeps both live.
    stream(host, key, bytes, cells, changes) {
      if (live ? live.heights || live.host!==host || live.key!==key : key!==0 || state.prefix) return 0;
      requireValid(Array.isArray(cells) && cells.length>0 && cells.length<=64);
      const active=new Set();
      for (const pair of cells) {
        requireValid(Array.isArray(pair) && pair.length===2 &&
          pair.every(v=>Number.isInteger(v) && v>=0 && v<64));
        active.add(pair.join(","));
      }
      requireValid(active.size===cells.length);
      let delta=0;
      for (const k of active) if (!state.tiles.has(k)) delta++;
      for (const k of state.tiles.keys()) if (!active.has(k)) delta++;
      requireValid(Number.isInteger(changes) && changes>=delta && changes<=64);
      const candidate={...state};
      const mesh=bake(bytes,candidate,changes,active);
      let fresh;
      try { fresh=key ? host.replace(key,mesh) : host.adopt(mesh); }
      finally { if (!fresh) mesh.destroy(); }
      if (!fresh) return 0;
      Object.assign(state,candidate);
      live={host,key:fresh};
      return fresh;
    },
    // First call starts a fully resident series. Subsequent calls require
    // the exact published handle. Never mix a partial stream into this cache.
    heights(host,key,bytes,budget,selective=false) {
      requireValid(typeof selective==="boolean");
      if (live ? !live.heights || live.host!==host || live.key!==key : key!==0 || state.prefix) return 0;
      const candidate={...state};
      const mesh=bake(bytes,candidate,budget,null,true);
      let fresh;
      try {
        remember(mesh,candidate.tiles);
        if (!key) fresh=host.adopt(mesh);
        else if (selective) fresh=host.replaceSelective(key,mesh,{shared});
        else fresh=host.replace(key,mesh);
      } finally {
        if (!fresh) host.discardCandidate(mesh);
      }
      if (!fresh) return 0;
      Object.assign(state,candidate);
      live={host,key:fresh,heights:true};
      return fresh;
    },
    shared,
    stats() {
      let bytes = state.prefix?.length ?? 0;
      for (const tile of state.tiles.values()) bytes += tile.data?.length ?? 0;
      return { rasterized: state.rasterized, tiles: state.tiles.size, bytes };
    },
    clear() {
      live=null;
      lineage = new WeakMap();
      state.prefix = null;
      state.tiles.clear();
      state.rasterized = 0;
    },
  });
}

// Recast uses an XZ chunky mesh. Keep triangle ordering and footprints
// identical, then invalidate all columns touching any edited triangle.
function dirtyHeights(before,after,xyz,indices,low,high,side,pad,width,depth,budget) {
  const end=48+4*xyz.length;
  requireValid(before.length===after.length && before.every((v,i)=>
    (i>=48 && i<end && i%12>=4 && i%12<8) || v===after[i]));
  const view=new DataView(before.buffer,before.byteOffset,before.byteLength);
  const changed=new Uint8Array(xyz.length/3);
  let bottom=Infinity,top=-Infinity;
  for(let i=0;i<xyz.length;i+=3){
    const y=view.getFloat32(52+4*i,true);
    changed[i/3]=!Object.is(y,xyz[i+1]);
    bottom=Math.min(bottom,y);
    top=Math.max(top,y);
  }
  requireValid(bottom===low[1] && top===high[1]);
  const dirty=new Set();
  for(let i=0;i<indices.length;i+=3){
    const a=indices[i],b=indices[i+1],c=indices[i+2];
    if(!changed[a] && !changed[b] && !changed[c])continue;
    function overlaps(axis,cell){
      const u=xyz[3*a+axis],v=xyz[3*b+axis],t=xyz[3*c+axis];
      return Math.max(u,v,t)>=low[axis]+cell*side-pad &&
        Math.min(u,v,t)<=low[axis]+(cell+1)*side+pad;
    }
    for(let z=0;z<depth;z++)for(let x=0;x<width;x++){
      if(overlaps(0,x) && overlaps(2,z))dirty.add(x+","+z);
      if(dirty.size>budget)throw new RangeError("Tile rasterization budget exceeded");
    }
  }
  return dirty;
}

function bake(bytes, state, budget = 64, active = null, heights = false) {
  requireValid(Number.isInteger(budget) && budget >= 0 && budget <= 64);
  requireValid(bytes instanceof Uint8Array && bytes.length >= 48);
  const data = new DataView(bytes.buffer, bytes.byteOffset, bytes.byteLength);
  let pos = 0;
  function word() { pos += 4; return data.getUint32(pos - 4, true); }
  function scalar() {
    pos += 4;
    const x = data.getFloat32(pos - 4, true);
    requireValid(Number.isFinite(x) && Math.abs(x) <= 8192);
    return x;
  }
  const point = () => ({ x: scalar(), y: scalar(), z: scalar() });
  const version = word(), tagged = version === 0x324e5342;
  requireValid(tagged || version === 0x314e5342);
  const n = word(), ni = word(), links = word(), boxes = word();
  requireValid(n >= 9 && n <= 49152 && n%3 === 0 && ni >= 3 && ni <= 49152 &&
    ni%3 === 0 && links <= 256 && boxes <= 256 &&
    bytes.length === 48 + 4*(n+ni) + 40*links + 24*boxes + (tagged ? 4*(ni/3) : 0));
  if (heights) requireValid(tagged && !links && !boxes);
  const cs = scalar(), ch = scalar(), walkableSlopeAngle = scalar();
  const tileSize = word(), walkableHeight = word(), walkableClimb = word(), walkableRadius = word();
  requireValid(cs >= 1/32 && cs <= 8 && ch >= 1/32 && ch <= 8 &&
    walkableSlopeAngle > 0 && walkableSlopeAngle < 90 && tileSize >= 16 && tileSize <= 128 &&
    walkableHeight >= 3 && walkableHeight <= 255 && walkableClimb < walkableHeight && walkableRadius <= 16);
  const xyz = Float32Array.from({length:n}, scalar);
  const indices = Uint32Array.from({length:ni}, word);
  requireValid(indices.every(i => i < n/3));
  for (let i = 0; i < ni; i += 3) {
    const a = indices[i]*3, b = indices[i+1]*3, c = indices[i+2]*3;
    const x = xyz[b]-xyz[a], y = xyz[b+1]-xyz[a+1], z = xyz[b+2]-xyz[a+2];
    const u = xyz[c]-xyz[a], v = xyz[c+1]-xyz[a+1], w = xyz[c+2]-xyz[a+2];
    requireValid((y*w-z*v)**2 + (z*u-x*w)**2 + (x*v-y*u)**2 > 1e-20);
  }
  const low = [Infinity, Infinity, Infinity], high = [-Infinity, -Infinity, -Infinity];
  for (let i = 0; i < n; ++i) {
    low[i%3] = Math.min(low[i%3], xyz[i]);
    high[i%3] = Math.max(high[i%3], xyz[i]);
  }
  const tiles = axis => Math.ceil((high[axis] - low[axis]) / (tileSize * cs));
  requireValid(tiles(0) * tiles(2) > 0 && tiles(0) * tiles(2) <= 64 && (high[1]-low[1])/ch <= 4096);
  const ids = new Set();
  const offMeshConnections = Array.from({length:links}, () => {
    const startPosition = point(), endPosition = point(), radius = scalar();
    const flags = word(), both = word(), userId = word();
    requireValid(radius > 0 && radius <= tileSize*cs && flags && flags <= 65535 &&
      both <= 1 && userId && !ids.has(userId));
    ids.add(userId);
    return { startPosition, endPosition, radius, flags, bidirectional: !!both, userId };
  });
  const geometryEnd = pos;
  const blockers = Array.from({length:boxes}, () => {
    const low = [scalar(), scalar(), scalar()], high = [scalar(), scalar(), scalar()];
    requireValid(low.every((v,i) => v < high[i]));
    return { low, high };
  });
  const tagsStart = pos;
  const permissions = new Uint16Array(63), areas = new Map();
  if (tagged) {
    // ChunkyTriMesh reorders triangles but preserves each ordered index triple.
    for (let i = 0; i < ni; i += 3) {
      const tag = word(), area = tag & 65535, flags = tag >>> 16;
      const key = indices.subarray(i, i+3).join(",");
      requireValid(area < 63 && flags && (!permissions[area] || permissions[area] === flags));
      requireValid(!areas.has(key) || areas.get(key) === area);
      permissions[area] = flags;
      areas.set(key, area);
    }
  } else permissions[0] = 1;
  const prefix = state && new Uint8Array(geometryEnd + pos - tagsStart);
  if (state) {
    prefix.set(bytes.subarray(0, geometryEnd));
    prefix.fill(0, 16, 20); // Ignore the variable blocker count.
    prefix.set(bytes.subarray(tagsStart), geometryEnd);
  }
  const reuse = state && state.prefix?.length === prefix.length && prefix.every((v,i) => v === state.prefix[i]);
  if (active && state.prefix) requireValid(reuse);
  const dirty = heights && state.prefix && !reuse
    ? dirtyHeights(state.prefix,prefix,xyz,indices,low,high,tileSize*cs,
                   (walkableRadius+5)*cs,tiles(0),tiles(2),budget) : null;
  const next = new Map();
  let rasterized = 0;
  function buildTile(tile, build) {
    // Include Recast border, integer truncation near negative bounds and
    // one extra cell for float rounding. Overlap is conservative in XZ.
    const pad = (walkableRadius + 5) * cs;
    const affects = b => b.high[0] >= tile.bmin[0]-pad && b.low[0] <= tile.bmax[0]+pad &&
      b.high[2] >= tile.bmin[2]-pad && b.low[2] <= tile.bmax[2]+pad;
    const mask = [...new Set(blockers.filter(affects).map(b => JSON.stringify(b)))].sort().join(";");
    const key = tile.x + "," + tile.y;
    if (active && !active.has(key))
      return {success:true,intermediates:{x:tile.x,y:tile.y}};
    const cached = (reuse || (dirty && !dirty.has(key))) && state.tiles.get(key);
    if (cached && cached.mask === mask) {
      next.set(key, cached);
      const data = cached.data && new UnsignedCharArray();
      if (data) data.copy(cached.data);
      return { success: true, data, intermediates: { x: tile.x, y: tile.y } };
    }
    if (rasterized >= budget)
      return { success:false, error:"Tile rasterization budget exceeded", intermediates:{x:tile.x,y:tile.y} };
    ++rasterized;
    const result = build();
    if (result.success) next.set(key, { token: {}, mask, data: result.data?.toTypedArray() });
    return result;
  }
  const result = generateTiledNavMesh(xyz, indices, {
    cs, ch, walkableSlopeAngle, tileSize, walkableHeight, walkableClimb, walkableRadius,
    areas: tagged ? areas : null, permissions,
    buildTile: state ? buildTile : undefined, offMeshConnections, blockers, minRegionArea: 0, mergeRegionArea: 0, maxSimplificationError: 0.1,
  });
  if (!result.success) throw new Error(result.error);
  const mesh = result.navMesh;
  try {
    let polygons = 0;
    for (let i = 0; i < mesh.getMaxTiles(); ++i) {
      const tile = mesh.getTile(i), header = tile.header();
      if (!header) continue;
      polygons += header.polyCount();
      for (let j = 0; j < header.offMeshConCount(); ++j) {
        const link = tile.offMeshCons(j);
        requireValid(ids.delete(link.userId() >>> 0));
        let endpoints = 0;
        for (let k = tile.polys(link.poly()).firstLink() >>> 0; k !== 0xffffffff;) {
          const edge = tile.links(k);
          if (edge.edge() < 2) endpoints |= 1 << edge.edge();
          k = edge.next() >>> 0;
        }
        requireValid(endpoints === 3);
      }
    }
    requireValid(!ids.size && polygons > 0 && polygons <= 4096);
    if (active) requireValid(active.size===next.size);
    if (state) Object.assign(state, { prefix, tiles: next, rasterized });
    return mesh;
  } catch (error) {
    mesh.destroy();
    throw error;
  }
}
