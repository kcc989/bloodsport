// Single synchronous query. All geometry and Detour allocations are call-local.
#include <DetourNavMeshBuilder.h>
#include <DetourNavMeshQuery.h>
#include <cstdint>
#include <vector>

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
    unsigned char* data = nullptr;
    int bytes = 0;
    if (!dtCreateNavMeshData(&p, &data, &bytes)) return -3;
    dtNavMesh mesh;
    if (dtStatusFailed(mesh.init(data, bytes, DT_TILE_FREE_DATA))) {
        dtFree(data);
        return -3;
    }
    dtNavMeshQuery query;
    if (dtStatusFailed(query.init(&mesh, 4096))) return -3;
    dtQueryFilter filter;
    filter.setIncludeFlags(include);
    filter.setExcludeFlags(exclude);
    // Use half-open cell ownership even for endpoints exactly on an edge.
    const dtPolyRef base = mesh.getPolyRefBase(mesh.getTileAt(0, 0, 0));
    auto cell = [&](Point a) { return int(a.z)*w + int(a.x); };
    const dtPolyRef first = base | cell(*start), last = base | cell(*goal);
    if (!query.isValidPolyRef(first, &filter) || !query.isValidPolyRef(last, &filter)) return 0;
    const float a[] = {start->x, 0, start->z}, b[] = {goal->x, 0, goal->z};
    std::vector<dtPolyRef> corridor(count);
    int length = 0;
    auto status = query.findPath(first, last, a, b, &filter, corridor.data(), &length, int(count));
    if (dtStatusFailed(status) || (status & (DT_BUFFER_TOO_SMALL | DT_OUT_OF_NODES))) return -3;
    if (!length || (status & DT_PARTIAL_RESULT) || corridor[length-1] != last) return 0;
    std::vector<float> corners(3 * (length+3));
    int n = 0;
    status = query.findStraightPath(a, b, corridor.data(), length, corners.data(),
                                    nullptr, nullptr, &n, length+3);
    if (dtStatusFailed(status) || (status & DT_STATUS_DETAIL_MASK) || !n) return -3;
    if (size_t(n) > capacity) return -2;
    for (int i = 0; i < n; ++i) out[i] = {corners[3*i], corners[3*i+2]};
    return n;
} catch (...) {
    return -3;
}
