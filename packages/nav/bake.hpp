// Recast's tiled heightfield pipeline, with bounded inputs and RAII ownership.
#include <Recast.h>
#include <set>
#include <cstring>

namespace {
struct Bake {
    float cell, height, slope;
    uint32_t tile, clearance, climb, radius;
};
struct Surface { uint16_t area, flags; };
using Permissions = std::array<uint16_t,64>;
struct Link {
    Position from, to;
    float radius;
    uint32_t flags, both, id;
};
struct Blocker { Position low, high; };
struct TileCoord { uint32_t x,z; };
struct Window { const TileCoord* cells; size_t size; uint32_t changes; };
struct Connections {
    std::vector<float> positions, radii;
    std::vector<unsigned short> flags;
    std::vector<unsigned char> directions, areas;
    std::vector<unsigned int> ids;
};

bool add_tile(Mesh& owner, const Bake& cfg, const float* positions, int vertexCount,
              const std::vector<int>& indices, const Connections& links, int x, int z,
              const float* low, const float* high, int& polygons,
              const Blocker* boxes, size_t boxCount, const TileSet& prior, const Surface* surfaces, const Permissions& permissions, int budget) {
    rcContext ctx(false);
    const int border = int(cfg.radius) + 3;
    const int side = int(cfg.tile) + 2*border;
    const float width = cfg.tile * cfg.cell;
    float from[] = {low[0] + x*width - border*cfg.cell, low[1], low[2] + z*width - border*cfg.cell};
    float to[] = {from[0]+side*cfg.cell, high[1]+cfg.height, from[2]+side*cfg.cell};
    // Match rcMarkBoxArea truncation, including negative border coordinates.
    // Compare the actual voxel masks in each expanded tile, independent of
    // box order and duplicates. Geometry, config and connections are fixed.
    auto tile = std::make_shared<TileBake>();
    for (size_t i = 0; i < boxCount; ++i) {
        auto lo = boxes[i].low, hi = boxes[i].high;
        int x0 = std::max(0, int((lo.x-from[0])/cfg.cell));
        int x1 = std::min(side-1, int((hi.x-from[0])/cfg.cell));
        int z0 = std::max(0, int((lo.z-from[2])/cfg.cell));
        int z1 = std::min(side-1, int((hi.z-from[2])/cfg.cell));
        if (x0 <= x1 && z0 <= z1)
            tile->mask.push_back({x0,x1,z0,z1,int((lo.y-from[1])/cfg.height),int((hi.y-from[1])/cfg.height)});
    }
    auto& mask = tile->mask;
    std::sort(mask.begin(), mask.end());
    mask.erase(std::unique(mask.begin(), mask.end()), mask.end());
    auto index = owner.cache.size();
    if (index < prior.size() && prior[index] && prior[index]->mask == mask) {
        auto& saved = *prior[index];
        owner.cache.push_back(prior[index]);
        if (saved.bytes.empty()) return true;
        if (saved.polygons + polygons + links.ids.size() > 4096) return false;
        auto data = static_cast<unsigned char*>(dtAlloc(saved.bytes.size(), DT_ALLOC_PERM));
        if (!data) return false;
        std::memcpy(data, saved.bytes.data(), saved.bytes.size());
        if (dtStatusFailed(owner.mesh.addTile(data, int(saved.bytes.size()), DT_TILE_FREE_DATA, 0, nullptr))) {
            dtFree(data);
            return false;
        }
        polygons += saved.polygons;
        ++owner.tiles;
        return true;
    }
    if (owner.rasterized >= budget) return false;
    owner.cache.push_back(tile);
    ++owner.rasterized;
    rcHeightfield solid;
    if (!rcCreateHeightfield(&ctx, solid, side, side, from, to, cfg.cell, cfg.height)) return false;
    const int count = int(indices.size()/3);
    std::vector<unsigned char> area(count, RC_NULL_AREA);
    rcMarkWalkableTriangles(&ctx, cfg.slope, positions, vertexCount, indices.data(), count, area.data());
    if (surfaces) {
        for (int i = 0; i < count; ++i)
            if (area[i] && surfaces[i].area) area[i] = static_cast<unsigned char>(surfaces[i].area);
    }
    if (!rcRasterizeTriangles(&ctx, positions, vertexCount, indices.data(), area.data(), count,
                              solid, int(cfg.climb))) return false;
    rcFilterLowHangingWalkableObstacles(&ctx, cfg.climb, solid);
    rcFilterLedgeSpans(&ctx, cfg.clearance, cfg.climb, solid);
    rcFilterWalkableLowHeightSpans(&ctx, cfg.clearance, solid);
    const int spans = rcGetHeightFieldSpanCount(&ctx, solid);
    if (!spans) return true;
    if (spans > 65535) return false;
    rcCompactHeightfield compact;
    if (!rcBuildCompactHeightfield(&ctx, cfg.clearance, cfg.climb, solid, compact)) return false;
    // Mark before erosion so the same agent radius applies around obstacles.
    for (size_t i = 0; i < boxCount; ++i) {
        auto& box = boxes[i];
        const float lo[] = {box.low.x, box.low.y, box.low.z};
        const float hi[] = {box.high.x, box.high.y, box.high.z};
        rcMarkBoxArea(&ctx, lo, hi, RC_NULL_AREA, compact);
    }
    if (!rcErodeWalkableArea(&ctx, cfg.radius, compact) ||
        !rcBuildDistanceField(&ctx, compact) ||
        !rcBuildRegions(&ctx, compact, border, 0, 0)) return false;
    rcContourSet contours;
    if (!rcBuildContours(&ctx, compact, 0.1f, 12, contours)) return false;
    if (!contours.nconts) return true;
    rcPolyMesh poly;
    if (!rcBuildPolyMesh(&ctx, contours, DT_VERTS_PER_POLYGON, poly)) return false;
    if (!poly.npolys) return true;
    if (poly.npolys + polygons + links.ids.size() > 4096 || poly.nverts >= 65535) return false;
    std::unique_ptr<rcPolyMeshDetail, decltype(&rcFreePolyMeshDetail)>
        detail(rcAllocPolyMeshDetail(), rcFreePolyMeshDetail);
    if (!detail || !rcBuildPolyMeshDetail(&ctx, poly, compact, 6*cfg.cell, cfg.height, *detail))
        return false;
    for (int i = 0; i < poly.npolys; ++i) {
        if (poly.areas[i] == RC_WALKABLE_AREA) poly.areas[i] = 0;
        poly.flags[i] = permissions[poly.areas[i]];
    }
    dtNavMeshCreateParams p{};
    p.verts = poly.verts;
    p.vertCount = poly.nverts;
    p.polys = poly.polys;
    p.polyFlags = poly.flags;
    p.polyAreas = poly.areas;
    p.polyCount = poly.npolys;
    p.nvp = poly.nvp;
    p.detailMeshes = detail->meshes;
    p.detailVerts = detail->verts;
    p.detailVertsCount = detail->nverts;
    p.detailTris = detail->tris;
    p.detailTriCount = detail->ntris;
    p.offMeshConVerts = links.positions.data();
    p.offMeshConRad = links.radii.data();
    p.offMeshConDir = links.directions.data();
    p.offMeshConAreas = links.areas.data();
    p.offMeshConFlags = links.flags.data();
    p.offMeshConUserID = links.ids.data();
    p.offMeshConCount = int(links.ids.size());
    p.walkableHeight = cfg.clearance * cfg.height;
    p.walkableRadius = cfg.radius * cfg.cell;
    p.walkableClimb = cfg.climb * cfg.height;
    p.tileX = x;
    p.tileY = z;
    p.cs = cfg.cell;
    p.ch = cfg.height;
    rcVcopy(p.bmin, poly.bmin);
    rcVcopy(p.bmax, poly.bmax);
    unsigned char* data = nullptr;
    int bytes = 0;
    if (!dtCreateNavMeshData(&p, &data, &bytes)) return false;
    std::unique_ptr<unsigned char, decltype(&dtFree)> guard(data, dtFree);
    tile->bytes.assign(data, data + bytes);
    tile->polygons = poly.npolys;
    guard.release();
    if (dtStatusFailed(owner.mesh.addTile(data, bytes, DT_TILE_FREE_DATA, 0, nullptr))) {
        dtFree(data);
        return false;
    }
    polygons += poly.npolys;
    ++owner.tiles;
    return true;
}

// Detour can silently omit connections that miss a surface. Require both
// outgoing links on each authored connection, including one-way connections.
bool connected(const dtNavMesh& mesh, std::set<uint32_t>& pending) {
    for (int i = 0; i < mesh.getMaxTiles(); ++i) {
        const auto tile = mesh.getTile(i);
        if (!tile->header) continue;
        for (int j = 0; j < tile->header->offMeshConCount; ++j) {
            const auto& link = tile->offMeshCons[j];
            if (!pending.erase(link.userId)) return false;
            unsigned endpoints = 0;
            for (auto k = tile->polys[link.poly].firstLink; k != DT_NULL_LINK; k = tile->links[k].next)
                if (tile->links[k].edge < 2) endpoints |= 1u << tile->links[k].edge;
            if (endpoints != 3) return false;
        }
    }
    return pending.empty();
}
}

namespace {
std::vector<uint8_t> encode(const Bake&, const float*, size_t, const uint32_t*, size_t,
                            const Link*, size_t, const Blocker*, size_t, const Surface*);

// Only vertical edits on a fixed tagged grid. Compare the actual recipe
// bytes so callers cannot accidentally understate the affected region.
bool invalidateHeights(TileSet& prior, const std::vector<uint8_t>& before,
    const std::vector<uint8_t>& after, const Bake& cfg, const float* xyz,
    size_t n, const uint32_t* indices, size_t ni, const float* low,
    const float* high, int w, int h, int budget) {
    if (prior.size()!=size_t(w*h) || before.size()!=after.size() ||
        !std::equal(before.begin(),before.begin()+48,after.begin()) ||
        !std::equal(before.begin()+48+4*n,before.end(),after.begin()+48+4*n)) return false;
    for (auto& tile : prior) if (!tile) return false;
    std::vector<bool> changed(n/3);
    float bottom=8192, top=-8192;
    for (size_t i=0; i<n; i+=3) {
        const size_t at=48+4*i;
        if (std::memcmp(&before[at],&after[at],4) ||
            std::memcmp(&before[at+8],&after[at+8],4)) return false;
        changed[i/3]=std::memcmp(&before[at+4],&after[at+4],4)!=0;
        uint32_t bits=0;
        for (int j=0; j<4; ++j) bits |= uint32_t(before[at+4+j]) << (8*j);
        float y;
        std::memcpy(&y,&bits,4);
        bottom=std::min(bottom,y);
        top=std::max(top,y);
    }
    if (bottom!=low[1] || top!=high[1]) return false;
    const double side=double(cfg.cell)*cfg.tile, pad=double(cfg.cell)*(cfg.radius+5);
    for (size_t i=0; i<ni; i+=3) {
        auto a=indices[i], b=indices[i+1], c=indices[i+2];
        if (!changed[a] && !changed[b] && !changed[c]) continue;
        auto overlaps=[&](int axis,int cell) {
            const auto u=xyz[3*a+axis], v=xyz[3*b+axis], t=xyz[3*c+axis];
            return std::max({u,v,t})>=low[axis]+cell*side-pad &&
                   std::min({u,v,t})<=low[axis]+(cell+1)*side+pad;
        };
        for (int z=0; z<h; ++z) for (int x=0; x<w; ++x) {
            auto& tile=prior[z*w+x];
            if (tile && overlaps(0,x) && overlaps(2,z)) {
                if (--budget<0) return false;
                tile.reset();
            }
        }
    }
    return true;
}

uint64_t construct(const Bake* cfg, const float* xyz, size_t n,
    const uint32_t* indices, size_t ni, const Link* links, size_t count,
    const Blocker* boxes, size_t boxCount, uint64_t old, const Surface* surfaces = nullptr, int budget = 64, bool selective = false, const Window* window = nullptr, bool heights = false) noexcept try {
    if (boxCount > 256 || (boxCount && !boxes)) return 0;
    for (size_t i = 0; i < boxCount; ++i) {
        auto lo = boxes[i].low, hi = boxes[i].high;
        if (!(lo.x < hi.x && lo.y < hi.y && lo.z < hi.z &&
              lo.x >= -8192 && lo.y >= -8192 && lo.z >= -8192 &&
              hi.x <= 8192 && hi.y <= 8192 && hi.z <= 8192)) return 0;
    }
    if (!cfg || !xyz || !indices || n < 9 || n > 49152 || n%3 || ni < 3 || ni > 49152 ||
        ni%3 || count > 256 || (count && !links)) return 0;
    if (!(cfg->cell >= 0.03125f && cfg->cell <= 8) || !(cfg->height >= 0.03125f && cfg->height <= 8) ||
        !(cfg->slope > 0 && cfg->slope < 90) || cfg->tile < 16 || cfg->tile > 128 ||
        cfg->clearance < 3 || cfg->clearance > 255 || cfg->climb >= cfg->clearance ||
        cfg->radius > 16) return 0;
    for (size_t i = 0; i < n; ++i) if (!(std::abs(xyz[i]) <= 8192)) return 0;
    for (size_t i = 0; i < ni; ++i) if (indices[i] >= n/3) return 0;
    // Reject degenerate faces before Recast normalizes them.
    for (size_t i = 0; i < ni; i += 3) {
        const float* a = xyz + 3*indices[i];
        const float* b = xyz + 3*indices[i+1];
        const float* c = xyz + 3*indices[i+2];
        float ab[3], ac[3], normal[3];
        rcVsub(ab, b, a);
        rcVsub(ac, c, a);
        rcVcross(normal, ab, ac);
        if (!(rcVdot(normal, normal) > 1e-20f)) return 0;
    }
    Permissions permissions{};
    if (!surfaces) permissions[0] = 1;
    else for (size_t i = 0; i < ni/3; ++i) {
        const auto s = surfaces[i];
        if (s.area >= RC_WALKABLE_AREA || !s.flags ||
            (permissions[s.area] && permissions[s.area] != s.flags)) return 0;
        permissions[s.area] = s.flags;
    }
    std::vector<int> tris(indices, indices + ni);
    float low[3], high[3];
    rcCalcBounds(xyz, int(n/3), low, high);
    const float side = cfg->cell * cfg->tile;
    const int w = int(std::ceil((high[0]-low[0])/side));
    const int h = int(std::ceil((high[2]-low[2])/side));
    if (w < 1 || h < 1 || w > 64 || h > 64 || w*h > 64 ||
        (high[1]-low[1])/cfg->height > 4096) return 0;
    Connections c;
    std::set<uint32_t> ids;
    for (size_t i = 0; i < count; ++i) {
        const auto& l = links[i];
        if (!l.id || !ids.insert(l.id).second || !l.flags || l.flags > 65535 ||
            l.both > 1 || !(l.radius > 0 && l.radius <= side)) return 0;
        for (const Position p : {l.from, l.to}) {
            if (!(std::abs(p.x) <= 8192 && std::abs(p.y) <= 8192 && std::abs(p.z) <= 8192)) return 0;
            c.positions.insert(c.positions.end(), {p.x,p.y,p.z});
        }
        c.radii.push_back(l.radius);
        c.flags.push_back(uint16_t(l.flags));
        c.directions.push_back(l.both ? DT_OFFMESH_CON_BIDIR : 0);
        c.areas.push_back(0);
        c.ids.push_back(l.id);
    }
    auto owner = std::make_unique<Mesh>();
    owner->tiles = 0;
    dtNavMeshParams params{};
    rcVcopy(params.orig, low);
    params.tileWidth = params.tileHeight = side;
    params.maxTiles = w*h;
    params.maxPolys = 4096;
    if (dtStatusFailed(owner->mesh.init(&params))) return 0;
    TileSet prior;
    std::vector<uint8_t> before;
    if (heights && (!old || !surfaces || count || boxCount || window)) return 0;
    if (old) {
        std::lock_guard<std::mutex> lock(gate);
        auto slot = lookup(old);
        if (!slot) return 0;
        prior = slot->mesh->cache;
        if (heights) {
            if (slot->mesh->closed) return 0;
            before=slot->mesh->recipe;
        }
    }
    // Keep grid indexing stable even across evictions and empty Recast
    // cells. A null entry is inactive, a cached empty cell is resident.
    std::array<bool,64> active{};
    if (window) {
        for (size_t i=0; i<window->size; ++i) {
            auto cell=window->cells[i];
            if (cell.x>=unsigned(w) || cell.z>=unsigned(h)) return 0;
            auto index=cell.z*w+cell.x;
            if (active[index]) return 0;
            active[index]=true;
        }
        unsigned changes=0;
        for (size_t i=0; i<size_t(w*h); ++i)
            changes += active[i] != (i<prior.size() && prior[i]);
        if (changes>window->changes) return 0;
    } else {
        // A blocker edit must never implicitly activate the rest of a recipe.
        for (size_t i=0; i<size_t(w*h); ++i)
            active[i]=prior.empty() || (i<prior.size() && prior[i]);
    }
    owner->recipe = encode(*cfg, xyz, n, indices, ni, links, count, boxes, boxCount, surfaces);
    if (heights && !invalidateHeights(prior,before,owner->recipe,*cfg,xyz,n,indices,ni,low,high,w,h,budget)) return 0;
    int polygons = 0;
    for (int z = 0; z < h; ++z)
        for (int x = 0; x < w; ++x) {
            if (!active[z*w+x]) { owner->cache.push_back(nullptr); continue; }
            if (!add_tile(*owner, *cfg, xyz, int(n/3), tris, c, x, z, low, high, polygons, boxes, boxCount, prior, surfaces, permissions, budget)) return 0;
        }
    if (!polygons || !connected(owner->mesh, ids) || !owner->prepare(polygons+int(count))) return 0;
    if (!old) return retain(std::move(owner));
    // Recheck the generation after the off-lock bake. Close or another update
    // may have won. The old mesh is destroyed after releasing the mutex.
    std::lock_guard<std::mutex> lock(gate);
    auto slot = lookup(old);
    if (!slot || slot->generation >= UINT64_MAX / slots.size()) return 0;
    if (selective) {
        owner->parent=old;
        owner->lastRoute=slot->mesh->lastRoute;
        for (const auto& route : slot->mesh->routes)
            if (direct(*slot->mesh,*owner,route.second,w)) owner->candidates.insert(route);
    }
    slot->mesh.swap(owner);
    return ++slot->generation * slots.size() + old % slots.size();
} catch (...) { return 0; }
}

#include "snapshot.hpp"
