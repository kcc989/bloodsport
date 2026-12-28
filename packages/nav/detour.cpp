#include <algorithm>
#include <DetourNavMeshBuilder.h>
#include <DetourNavMeshQuery.h>
#include <DetourNode.h>
#include <cstdint>
#include <vector>

#include <array>
#include <cmath>
#include <map>
#include <memory>
#include <mutex>

// Pristine dtCreateNavMeshData output. addTile mutates its own copy while
// linking, so snapshots never contain pointers or links into a live mesh.
struct TileBake {
    std::vector<std::array<int,6>> mask;
    std::vector<unsigned char> bytes;
    int polygons = 0;
};
using TileSet = std::vector<std::shared_ptr<const TileBake>>;

struct Lane {
    bool transferable;
    int leg;
    unsigned link;
    float departure[3], arrival[3];

    dtQueryFilter filter;
    float pos[3], end[3];
    dtPolyRef path[1024];
    int count;
};

struct GroundAccess {
    dtPolyRef ref;
    unsigned short flags;
    unsigned char area;
};

struct Mesh {
    std::vector<GroundAccess> ground;
    uint64_t closed = 0;
    std::map<int,Lane> routes;
    uint64_t parent = 0;
    std::map<int,Lane> candidates;
    int lastRoute = 0;
    TileSet cache;
    int rasterized = 0;
    dtNavMesh mesh;
    dtNavMeshQuery query;
    std::vector<dtPolyRef> corridor;
    std::vector<float> corners;

    std::vector<unsigned char> kinds;
    std::vector<dtPolyRef> refs;
    int tiles = 1;
    std::vector<uint8_t> recipe;

    bool prepare(int count) {
        // DetourNavMeshQuery::findPath keys nodes by (polyRef, crossSide).
        // A weighted tiled route can visit one polygon from multiple sides.
        if (tiles > 1) count *= DT_MAX_STATES_PER_NODE;
        corridor.resize(count);
        corners.resize(3 * (count + 3));
        kinds.resize(count + 3);
        refs.resize(count + 3);
        return dtStatusSucceed(query.init(&mesh, std::max(8, count)));
    }

    bool init(dtNavMeshCreateParams& p) {
        unsigned char* data = nullptr;
        int bytes = 0;
        if (!dtCreateNavMeshData(&p, &data, &bytes)) return false;
        if (dtStatusFailed(mesh.init(data, bytes, DT_TILE_FREE_DATA))) {
            dtFree(data);
            return false;
        }
        return prepare(p.polyCount);
    }

    int route(dtPolyRef first, dtPolyRef last, const float* a, const float* b,
              const dtQueryFilter& filter, int detail = 0, dtPolyRef* reached = nullptr) {
        if (!query.isValidPolyRef(first, &filter) || !query.isValidPolyRef(last, &filter)) return 0;
        int length = 0;
        auto status = query.findPath(first, last, a, b, &filter, corridor.data(), &length, int(corridor.size()));
        if (dtStatusFailed(status) || (status & (DT_BUFFER_TOO_SMALL | DT_OUT_OF_NODES))) return -3;
        if (!length) return 0;
        const auto tail = corridor[length-1];
        float closest[3];
        if ((status & DT_PARTIAL_RESULT) || tail != last) {
            if (!reached) return 0;
            if (dtStatusFailed(query.closestPointOnPoly(tail, b, closest, nullptr))) return -3;
            b = closest;
        }
        if (reached) *reached = tail;
        int n = 0;
        status = query.findStraightPath(a, b, corridor.data(), length, corners.data(),
                                        kinds.data(), refs.data(), &n, length+3, detail);
        if (dtStatusFailed(status) || (status & DT_STATUS_DETAIL_MASK) || !n) return -3;
        return n;
    }
};

struct Point { float x, z; };

extern "C" int32_t bs_detour_path(uint32_t width, uint32_t height,
    const uint16_t* flags, size_t count, uint16_t include, uint16_t exclude,
    const Point* start, const Point* goal, Point* out, size_t capacity) noexcept try {
    if (!width || !height || width > 64 || height > 64 || count != width * height ||
        !flags || !start || !goal || (capacity && !out)) return -1;
    auto inside = [&](Point p) {
        return p.x >= 0 && p.z >= 0 && p.x < width && p.z < height;
    };
    if (!inside(*start) || !inside(*goal)) return -1;
    const int w = width, h = height;
    std::vector<unsigned short> vertices, polys;
    std::vector<unsigned char> areas(count, 0);
    for (int z = 0; z <= h; ++z)
        for (int x = 0; x <= w; ++x)
            vertices.insert(vertices.end(), {uint16_t(x), 0, uint16_t(z)});
    // Clockwise vertices followed by four neighbour indices. 0xffff is a wall.
    for (int z = 0; z < h; ++z) {
        for (int x = 0; x < w; ++x) {
            const int v = z * (w + 1) + x, i = z * w + x;
            for (int n : {v, v+w+1, v+w+2, v+1, x ? i-1 : -1,
                          z+1 < h ? i+w : -1, x+1 < w ? i+1 : -1, z ? i-w : -1})
                polys.push_back(uint16_t(n));
        }
    }
    dtNavMeshCreateParams p{};
    p.verts = vertices.data();
    p.vertCount = (w+1)*(h+1);
    p.polys = polys.data();
    p.polyFlags = flags;
    p.polyAreas = areas.data();
    p.polyCount = int(count);
    p.nvp = 4;
    p.cs = p.ch = 1;
    p.bmax[0] = float(w);
    p.bmax[1] = 1;
    p.bmax[2] = float(h);
    Mesh instance;
    if (!instance.init(p)) return -3;
    auto& mesh = instance.mesh;
    dtQueryFilter filter;
    filter.setIncludeFlags(include);
    filter.setExcludeFlags(exclude);
    // Use half-open cell ownership even for endpoints exactly on an edge.
    const dtPolyRef base = mesh.getPolyRefBase(mesh.getTileAt(0, 0, 0));
    auto cell = [&](Point a) { return int(a.z)*w + int(a.x); };
    const dtPolyRef first = base | cell(*start), last = base | cell(*goal);
    const float a[] = {start->x, 0, start->z}, b[] = {goal->x, 0, goal->z};
    int n = instance.route(first, last, a, b, filter);
    if (n <= 0) return n;
    auto& corners = instance.corners;
    if (size_t(n) > capacity) return -2;
    for (int i = 0; i < n; ++i) out[i] = {corners[3*i], corners[3*i+2]};
    return n;
} catch (...) {
    return -3;
}

// Persistent triangle meshes. The mutex protects both lifetime and Detour
// scratch memory. Keys never contain addresses and retired keys never wrap.
namespace {
struct Slot {
    uint64_t generation = 0;
    std::unique_ptr<Mesh> mesh;
};
std::array<Slot, 64> slots;
std::mutex gate;
Slot* lookup(uint64_t key) {
    Slot& s = slots[key % slots.size()];
    return s.mesh && s.generation == key / slots.size() ? &s : nullptr;
}

uint64_t retain(std::unique_ptr<Mesh> owner) {
    std::lock_guard<std::mutex> lock(gate);
    for (size_t i = 0; i < slots.size(); ++i) {
        auto& slot = slots[i];
        if (slot.mesh || slot.generation >= UINT64_MAX / slots.size()) continue;
        slot.mesh = std::move(owner);
        return ++slot.generation * slots.size() + i;
    }
    return 0;
}

struct Position { float x, y, z; };

int project(Mesh& m, const dtQueryFilter& filter, Position point, float radius,
            dtPolyRef& ref, float* hit) {
    const float point3[] = {point.x, point.y, point.z};
    const float extent[] = {radius, radius, radius};
    if (!(radius >= 0 && radius <= 65535)) return -1;
    for (float v : point3) if (!(std::abs(v) <= 131070)) return -1;
    auto status = m.query.findNearestPoly(point3, extent, &filter, &ref, hit);
    if (dtStatusFailed(status)) return -3;
    if (!ref) return 0;
    float distance2 = 0;
    for (int i = 0; i < 3; ++i) {
        float d = hit[i] - point3[i];
        distance2 += d*d;
    }
    return distance2 <= radius*radius ? 1 : 0;
}
}

extern "C" uint64_t bs_detour_create(const uint16_t* xyz, size_t n,
    const uint16_t* indices, size_t ni, const uint16_t* flags, size_t count) noexcept try {
    if (!xyz || !indices || !flags || !count || count > 4096 || ni != count*3 ||
        n < 9 || n > 4096*9 || n % 3) return 0;
    std::vector<uint16_t> polys(count * 6, 0xffff);
    std::vector<unsigned char> areas(count, 0);
    std::map<std::pair<uint16_t,uint16_t>, size_t> edges;
    for (size_t i = 0; i < count; ++i) {
        const uint16_t* tri = indices + 3*i;
        for (int j = 0; j < 3; ++j) {
            const auto a = tri[j], b = tri[(j+1)%3];
            if (a >= n/3 || b >= n/3) return 0;
            polys[6*i+j] = a;
            // Reject duplicate directed edges, including non-manifold triples.
            if (!edges.emplace(std::make_pair(a,b), 6*i+j+3).second) return 0;
            auto other = edges.find({b,a});
            if (other != edges.end()) {
                polys[other->second] = uint16_t(i);
                polys[6*i+j+3] = uint16_t(other->second / 6);
            }
        }
        const auto a = xyz + tri[0]*3, b = xyz + tri[1]*3, c = xyz + tri[2]*3;
        if (int64_t(b[0]-a[0])*(c[2]-a[2]) >= int64_t(b[2]-a[2])*(c[0]-a[0])) return 0;
    }
    dtNavMeshCreateParams p{};
    p.verts = xyz;
    p.vertCount = int(n/3);
    p.polys = polys.data();
    p.polyFlags = flags;
    p.polyAreas = areas.data();
    p.polyCount = int(count);
    p.nvp = 3;
    p.cs = p.ch = 1;
    for (size_t i = 0; i < n; ++i)
        p.bmax[i%3] = std::max(p.bmax[i%3], float(xyz[i])+1);
    auto owner = std::make_unique<Mesh>();
    if (!owner->init(p)) return 0;
    return retain(std::move(owner));
} catch (...) { return 0; }

extern "C" int32_t bs_detour_destroy(uint64_t key) {
    std::lock_guard<std::mutex> lock(gate);
    auto slot = lookup(key);
    if (!slot) return 0;
    slot->mesh.reset();
    return 1;
}

// One projection for nearest, two projections plus a corridor for routing.
extern "C" int32_t bs_detour_marked(uint64_t key, uint16_t include, uint16_t exclude,
    float radius, const Position* start, const Position* end, int32_t route,
    Position* output, size_t capacity, uint32_t* marks, size_t markCount) {
    std::lock_guard<std::mutex> lock(gate);
    auto slot = lookup(key);
    if (!slot) return -4;
    if (!start || !end || (!output && capacity) || (!marks && markCount)) return -1;
    auto& m = *slot->mesh;
    dtQueryFilter filter;
    filter.setIncludeFlags(include);
    filter.setExcludeFlags(exclude);
    dtPolyRef first = 0, last = 0;
    float a[3], b[3];
    int status = project(m, filter, *start, radius, first, a);
    if (status <= 0) return status;
    if (!route) {
        if (!capacity) return -2;
        output[0] = {a[0], a[1], a[2]};
        return 1;
    }
    status = project(m, filter, *end, radius, last, b);
    if (status <= 0) return status;
    int n = m.route(first, last, a, b, filter);
    if (n <= 0) return n;
    if (size_t(n) > capacity || (markCount && size_t(n) > markCount)) return -2;
    for (int i = 0; i < n; ++i) {
        if (markCount) {
            const auto link = (m.kinds[i] & DT_STRAIGHTPATH_OFFMESH_CONNECTION)
                ? m.mesh.getOffMeshConnectionByRef(m.refs[i]) : nullptr;
            marks[i] = link ? link->userId : 0;
        }
        const auto v = m.corners.data() + 3*i;
        output[i] = {v[0], v[1], v[2]};
    }
    return n;
}


extern "C" int32_t bs_detour_search(uint64_t key, uint16_t include, uint16_t exclude,
    float radius, const Position* start, const Position* end, int32_t route,
    Position* output, size_t capacity) {
    return bs_detour_marked(key, include, exclude, radius, start, end, route, output, capacity,
                            nullptr, 0);
}

extern "C" int32_t bs_detour_tiles(uint64_t key) {
    std::lock_guard<std::mutex> lock(gate);
    auto slot = lookup(key);
    return slot ? slot->mesh->tiles : 0;
}

extern "C" int32_t bs_detour_rasterized(uint64_t key) {
    std::lock_guard<std::mutex> lock(gate);
    auto slot = lookup(key);
    return slot ? slot->mesh->rasterized : 0;
}

// A fresh dtNavMesh may recycle every raw polygon number, even for a
// different tile. Require identical pristine geometry at the same index,
// and verify the ground portals after Detour reconnects the tiles.
static bool direct(const Mesh& previous, Mesh& next, const Lane& lane, int width) {
    if (!lane.transferable || lane.link || lane.leg != lane.count) return false;
    for (int i=0; i<lane.count; ++i) {
        const dtMeshTile* tile;
        const dtPoly* poly;
        if (dtStatusFailed(next.mesh.getTileAndPolyByRef(lane.path[i],&tile,&poly)) ||
            poly->getType()!=DT_POLYTYPE_GROUND ||
            !(poly->flags & lane.filter.getIncludeFlags()) ||
            (poly->flags & lane.filter.getExcludeFlags())) return false;
        const int x=tile->header->x, z=tile->header->y;
        const size_t index=z*width+x;
        if (index>=previous.cache.size() || index>=next.cache.size() ||
            previous.cache[index]!=next.cache[index] ||
            previous.mesh.getTileRefAt(x,z,0)!=next.mesh.getTileRefAt(x,z,0)) return false;
        if (i+1<lane.count) {
            unsigned j=poly->firstLink;
            while (j!=DT_NULL_LINK && tile->links[j].ref!=lane.path[i+1]) j=tile->links[j].next;
            if (j==DT_NULL_LINK) return false;
        }
    }
    float xyz[9];
    int points=0;
    auto status=next.query.findStraightPath(lane.pos,lane.end,lane.path,lane.count,xyz,nullptr,nullptr,&points,3);
    return dtStatusSucceed(status) && !(status & DT_STATUS_DETAIL_MASK) && points>0 && points<=2;
}

extern "C" int bs_detour_carry(uint64_t key, uint64_t parent, int id) {
    std::lock_guard<std::mutex> lock(gate);
    auto slot=lookup(key);
    if (!slot || !parent || slot->mesh->parent!=parent) return -4;
    auto& m=*slot->mesh;
    auto it=m.candidates.find(id);
    if (it==m.candidates.end()) return 0;
    if (m.routes.size()>=256) return -5;
    if (m.lastRoute==INT32_MAX) return -3;
    auto node=m.candidates.extract(it);
    node.key()=++m.lastRoute;
    m.routes.insert(std::move(node));
    return m.lastRoute;
}

#include "bake.hpp"

struct Corner { Position point; uint32_t kind, area, link; };

extern "C" int32_t bs_detour_detail(uint64_t key, uint16_t include, uint16_t exclude,
    float radius, const Position* start, const Position* goal, int32_t crossings,
    const float* costs, size_t count, Corner* out, size_t capacity) {
    std::lock_guard<std::mutex> lock(gate);
    auto slot = lookup(key);
    if (!slot) return -4;
    if (!start || !goal || (capacity && !out) || (count && !costs) ||
        count > DT_MAX_AREAS || crossings < 0 || crossings > 2) return -1;
    dtQueryFilter filter;
    filter.setIncludeFlags(include);
    filter.setExcludeFlags(exclude);
    for (size_t i = 0; i < count; ++i) {
        if (!(costs[i] >= 1 && costs[i] <= 10000)) return -1;
        filter.setAreaCost(int(i), costs[i]);
    }
    auto& m = *slot->mesh;
    dtPolyRef first = 0, last = 0, reached = 0;
    float a[3], b[3];
    int status = project(m, filter, *start, radius, first, a);
    if (status <= 0) return status;
    status = project(m, filter, *goal, radius, last, b);
    if (status <= 0) return status;
    const int n = m.route(first, last, a, b, filter, crossings, &reached);
    if (n <= 0) return n;
    if (size_t(n) > capacity) return -2;
    for (int i = 0; i < n; ++i) {
        const auto v = m.corners.data() + 3*i;
        const auto ref = m.refs[i] ? m.refs[i] : reached;
        unsigned char area = 0;
        m.mesh.getPolyArea(ref, &area);
        const auto link = (m.kinds[i] & DT_STRAIGHTPATH_OFFMESH_CONNECTION)
            ? m.mesh.getOffMeshConnectionByRef(ref) : nullptr;
        out[i] = {{v[0],v[1],v[2]}, m.kinds[i], area, link ? link->userId : 0};
    }
    return reached == last ? n : -10000-n;
}

struct DebugLine { Position a, b; uint32_t kind, tag; };
static_assert(sizeof(DebugLine) == 32);

extern "C" int32_t bs_detour_debug(uint64_t key, uint16_t include, uint16_t exclude,
                                   DebugLine* out, size_t capacity) {
    std::lock_guard<std::mutex> lock(gate);
    auto slot = lookup(key);
    if (!slot) return -4;
    if (capacity && !out) return -1;
    const auto& mesh = slot->mesh->mesh;
    const auto& query = slot->mesh->query;
    dtQueryFilter filter;
    filter.setIncludeFlags(include);
    filter.setExcludeFlags(exclude);
    // Segmented portals can cover only part of a tile edge. Ask Detour to
    // split them and classify gaps with the same filter used for routing.
    constexpr int limit = 256;
    float vertices[limit*6];
    dtPolyRef neighbors[limit];
    auto collect = [&](DebugLine* dst) -> int {
        int count = 0;
        for (int t = 0; t < mesh.getMaxTiles(); ++t) {
            const auto* tile = mesh.getTile(t);
            if (!tile || !tile->header) continue;
            const auto base = mesh.getPolyRefBase(tile);
            for (int p = 0; p < tile->header->polyCount; ++p) {
                const auto& poly = tile->polys[p];
                if (poly.getType() != DT_POLYTYPE_GROUND || !query.isValidPolyRef(base | p, &filter)) continue;
                int n = 0;
                auto status = query.getPolyWallSegments(base | p, &filter, vertices, neighbors, &n, limit);
                if (dtStatusFailed(status) || (status & DT_STATUS_DETAIL_MASK)) return -3;
                if (size_t(count + n) > capacity) return -2;
                if (dst) for (int i = 0; i < n; ++i) {
                    const float* v = vertices + 6*i;
                    dst[count+i] = {{v[0],v[1],v[2]}, {v[3],v[4],v[5]}, neighbors[i] ? 1u : 0u, poly.getArea()};
                }
                count += n;
            }
        }
        return count;
    };
    // Validate capacity before writing. Both passes share the mesh lock.
    int count = collect(nullptr);
    return count > 0 ? collect(out) : count;
}

extern "C" int32_t bs_detour_slide(uint64_t key, uint16_t include, uint16_t exclude,
    float radius, const Position* start, const Position* goal, Position* out, size_t capacity) {
    std::lock_guard<std::mutex> lock(gate);
    auto slot = lookup(key);
    if (!slot) return -4;
    if (!capacity) return -2;
    if (!out || !start || !goal) return -1;
    dtQueryFilter filter;
    filter.setIncludeFlags(include);
    filter.setExcludeFlags(exclude);
    auto& mesh = *slot->mesh;
    dtPolyRef first;
    float source[3], result[3], surface[3];
    const float dest[] = {goal->x, goal->y, goal->z};
    for (float v : dest) if (!(std::abs(v) <= 131070)) return -1;
    const int hit = project(mesh,filter,*start,radius,first,source);
    if (hit != 1) return hit;
    dtPolyRef visited[64];
    int count = 0;
    const auto status = mesh.query.moveAlongSurface(first,source,dest,&filter,result,visited,&count,64);
    if (dtStatusFailed(status) || (status & DT_STATUS_DETAIL_MASK) || !count) return -3;
    // Keep the reached polygon. A fresh nearest query could jump a gap or floor.
    if (dtStatusFailed(mesh.query.closestPointOnPoly(visited[count-1],result,surface,nullptr))) return -3;
    out[0] = {surface[0],surface[1],surface[2]};
    return 1;
}

#include <DetourPathCorridor.h>

static bool nextLeg(Mesh& m, Lane& lane) {
    lane.link=0;
    lane.leg=lane.count;
    for (int i=0;i<lane.count;++i) {
        const auto* link=m.mesh.getOffMeshConnectionByRef(lane.path[i]);
        if (!link) continue;
        if (i==0 || i+1>=lane.count || !link->userId) return false;
        lane.link=link->userId;
        lane.leg=i;
        return dtStatusSucceed(m.mesh.getOffMeshConnectionPolyEndPoints(
            lane.path[i-1],lane.path[i],lane.departure,lane.arrival));
    }
    return true;
}

// Corridors belong to the exact mesh generation that issued the ID.
// Stage moves separately so short output and failed queries cannot advance it.
static int plan(bool allowLinks, int replace, uint64_t key, uint16_t include, uint16_t exclude, float radius,
    const Position* a, const Position* b, const float* costs, size_t length) noexcept try {
    std::lock_guard<std::mutex> lock(gate);
    auto slot = lookup(key);
    if (!slot) return -4;
    auto& m = *slot->mesh;
    if (!a || !b || length>64 || (length && !costs)) return -1;
    auto current = m.routes.find(replace);
    if (replace) {
        if (current==m.routes.end()) return -4;
        if (current->second.link) return -6;
    } else {
        if (m.routes.size()>=256) return -5;
        if (m.lastRoute==INT32_MAX) return -3;
    }
    Lane lane{};
    lane.transferable = !allowLinks && !length;
    lane.filter.setIncludeFlags(include);
    lane.filter.setExcludeFlags(exclude);
    for (size_t i=0;i<length;++i) {
        if (!(costs[i]>=1 && costs[i]<=10000)) return -1;
        lane.filter.setAreaCost(int(i),costs[i]);
    }
    dtPolyRef start, end;
    int hit = project(m,lane.filter,*a,radius,start,lane.pos);
    if (hit!=1) return hit;
    hit = project(m,lane.filter,*b,radius,end,lane.end);
    if (hit!=1) return hit;
    auto status = m.query.findPath(start,end,lane.pos,lane.end,&lane.filter,lane.path,&lane.count,1024);
    if (dtStatusFailed(status) || status & (DT_BUFFER_TOO_SMALL|DT_OUT_OF_NODES)) return -3;
    if (!lane.count || lane.path[lane.count-1]!=end || status & DT_PARTIAL_RESULT) return 0;
    if (!nextLeg(m,lane)) return -3;
    if (!allowLinks && lane.link) return 0;
    if (replace) {
        current->second=lane;
        return replace;
    }
    m.routes.emplace(++m.lastRoute,lane);
    return m.lastRoute;
} catch (...) { return -3; }

extern "C" int bs_detour_plan(uint64_t key, uint16_t include, uint16_t exclude, float radius,
    const Position* a, const Position* b, const float* costs, size_t length) {
    return plan(false,0,key,include,exclude,radius,a,b,costs,length);
}

extern "C" int bs_detour_journey(uint64_t key, uint16_t include, uint16_t exclude, float radius,
    const Position* a, const Position* b, const float* costs, size_t length) {
    return plan(true,0,key,include,exclude,radius,a,b,costs,length);
}

extern "C" int bs_detour_retarget(uint64_t key, int id, uint16_t include, uint16_t exclude, float radius,
    const Position* a, const Position* b, const float* costs, size_t length) {
    if (id<=0) return -4;
    return plan(false,id,key,include,exclude,radius,a,b,costs,length);
}

struct Passage { Position entry, exit; uint32_t id, polygons; };

extern "C" int bs_detour_passage(uint64_t key, int id, Passage* out, size_t capacity) {
    std::lock_guard<std::mutex> lock(gate);
    auto slot=lookup(key);
    if (!slot) return -4;
    auto it=slot->mesh->routes.find(id);
    if (it==slot->mesh->routes.end()) return -4;
    if (!capacity || !out) return -2;
    const auto& lane=it->second;
    const auto* a=lane.link ? lane.departure : lane.end;
    const auto* b=lane.link ? lane.arrival : lane.end;
    out[0]={{a[0],a[1],a[2]},{b[0],b[1],b[2]},lane.link,uint32_t(lane.leg)};
    return 1;
}

extern "C" int bs_detour_ack(uint64_t key, int id, uint32_t link, float tolerance) {
    std::lock_guard<std::mutex> lock(gate);
    auto slot=lookup(key);
    if (!slot) return -4;
    auto it=slot->mesh->routes.find(id);
    if (it==slot->mesh->routes.end()) return -4;
    if (!(tolerance>=0 && tolerance<=65535)) return -1;
    Lane& lane=it->second;
    if (!link || lane.link!=link || lane.leg!=1) return 0;
    float d2=0;
    for (int i=0;i<3;i++) {
        float d=lane.departure[i]-lane.pos[i];
        d2+=d*d;
    }
    if (d2>tolerance*tolerance) return 0;
    Lane staged=lane;
    staged.count-=2;
    std::copy_n(lane.path+2,staged.count,staged.path);
    std::copy_n(lane.arrival,3,staged.pos);
    if (!nextLeg(*slot->mesh,staged)) return -3;
    lane=staged;
    return 1;
}

extern "C" int bs_detour_follow(uint64_t key, int id, const Position* next, size_t n,
                               Position* out, size_t capacity) {
    std::lock_guard<std::mutex> lock(gate);
    auto slot = lookup(key);
    if (!slot) return -4;
    auto& m = *slot->mesh;
    auto it = m.routes.find(id);
    if (it==m.routes.end()) return -4;
    if (n>1 || (n && !next) || (capacity && !out)) return -1;
    auto& lane = it->second;
    dtPolyRef path[1088];
    int count = lane.leg;
    std::copy_n(lane.path,count,path);
    float pos[3];
    std::copy_n(lane.pos,3,pos);
    if (n) {
        dtPolyRef visited[64];
        int seen = 0;
        float result[3], dest[] = {next->x,next->y,next->z};
        for (float x : dest) if (!(std::abs(x)<=131070)) return -1;
        auto status = m.query.moveAlongSurface(path[0],pos,dest,&lane.filter,result,visited,&seen,64);
        if (dtStatusFailed(status) || status & DT_STATUS_DETAIL_MASK || !seen) return -3;
        count = dtMergeCorridorStartMoved(path,count,1088,visited,seen);
        if (count+lane.count-lane.leg>1024 || path[0]!=visited[seen-1]) return -3;
        if (dtStatusFailed(m.query.closestPointOnPoly(path[0],result,pos,nullptr))) return -3;
    }
    int corners=0;
    float xyz[1027*3];
    auto status=m.query.findStraightPath(pos,lane.link ? lane.departure : lane.end,path,count,xyz,nullptr,nullptr,&corners,1027);
    if (dtStatusFailed(status) || status & DT_STATUS_DETAIL_MASK || !corners) return -3;
    if (size_t(corners)>capacity) return -2;
    for (int i=0;i<corners;++i) out[i]={xyz[3*i],xyz[3*i+1],xyz[3*i+2]};
    if (n) {
        std::copy_n(pos,3,lane.pos);
        const int tail=lane.count-lane.leg;
        std::copy_n(lane.path+lane.leg,tail,path+count);
        std::copy_n(path,count+tail,lane.path);
        lane.count=count+tail;
        lane.leg=count;
    }
    return corners;
}

extern "C" int bs_detour_forget(uint64_t key, int id) {
    std::lock_guard<std::mutex> lock(gate);
    auto slot=lookup(key);
    return slot && slot->mesh->routes.erase(id);
}

// Keep the baked tile bytes pristine. Only live ground polygons change,
// so links keep their independently authored traversal permissions.
extern "C" uint64_t bs_detour_areas(uint64_t key, const uint32_t* areas, size_t count) noexcept try {
    if (count > 63 || (count && !areas)) return 0;
    uint64_t mask = 0;
    for (size_t i=0; i<count; ++i) {
        if (areas[i] >= 63 || (mask & (uint64_t(1) << areas[i]))) return 0;
        mask |= uint64_t(1) << areas[i];
    }
    std::lock_guard<std::mutex> lock(gate);
    auto* slot = lookup(key);
    if (!slot || slot->generation >= UINT64_MAX / slots.size()) return 0;
    auto& m = *slot->mesh;
    if (m.ground.empty()) {
        std::vector<GroundAccess> ground;
        const auto& mesh = m.mesh;
        for (int t=0; t<mesh.getMaxTiles(); ++t) {
            const auto* tile = mesh.getTile(t);
            if (!tile || !tile->header) continue;
            const auto base = mesh.getPolyRefBase(tile);
            for (int i=0; i<tile->header->polyCount; ++i) {
                const auto& p = tile->polys[i];
                if (p.getType()==DT_POLYTYPE_GROUND)
                    ground.push_back({base | dtPolyRef(i),p.flags,p.getArea()});
            }
        }
        m.ground.swap(ground);
    }
    uint64_t present = 0;
    for (auto p : m.ground) present |= uint64_t(1) << p.area;
    if (mask & ~present) return 0;
    auto apply = [&](uint64_t bits) {
        for (auto p : m.ground) {
            auto flags = bits & (uint64_t(1)<<p.area) ? 0 : p.flags;
            if (dtStatusFailed(m.mesh.setPolyFlags(p.ref,flags))) return false;
        }
        return true;
    };
    if (!apply(mask)) { apply(m.closed); return 0; }
    m.closed=mask;
    m.routes.clear();
    m.candidates.clear();
    m.parent=0;
    m.rasterized=0;
    return ++slot->generation * slots.size() + key % slots.size();
} catch (...) { return 0; }
