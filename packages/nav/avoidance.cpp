// The application provides a local snapshot. No actor registry or integration.
#include <DetourObstacleAvoidance.h>
#include <algorithm>
#include <cmath>
#include <cstddef>
#include <cstdint>

struct Point { float x, z; };
struct Motion { Point position, velocity, desired; float radius; };
struct Segment { Point a, b; };
struct Avoidance { float speed, horizon; };

static bool valid(Point p) {
    return std::abs(p.x) <= 131070 && std::abs(p.z) <= 131070;
}
static bool valid(Motion m) {
    return valid(m.position) && valid(m.velocity) && valid(m.desired)
        && m.radius > 0 && m.radius <= 8192;
}
static float distance(Point a, Point b) {
    return std::hypot(b.x - a.x, b.z - a.z);
}

extern "C" int32_t bs_detour_avoid(const Motion* self, const Motion* others, size_t count,
    const Segment* walls, size_t wallCount, const Avoidance* config, Point* result) {
    if (!self || !config || !result || (count && !others) || (wallCount && !walls) ||
        count > 64 || wallCount > 64 || !valid(*self) ||
        !(config->speed >= 0.001f && config->speed <= 8192) ||
        !(config->horizon >= 0.001f && config->horizon <= 60)) return 0;
    dtObstacleAvoidanceQuery query;
    if (!query.init(std::max(1, int(count)), std::max(1, int(wallCount)))) return 0;
    for (size_t i = 0; i < count; ++i) {
        const auto& m = others[i];
        // Detour normalizes the separation vector when selecting a side.
        if (!valid(m) || distance(m.position, self->position) < 1e-6f) return 0;
        const float p[] = {m.position.x, 0, m.position.z};
        const float v[] = {m.velocity.x, 0, m.velocity.z};
        const float d[] = {m.desired.x, 0, m.desired.z};
        query.addCircle(p, m.radius, v, d);
    }
    for (size_t i = 0; i < wallCount; ++i) {
        const auto& w = walls[i];
        if (!valid(w.a) || !valid(w.b) || distance(w.a, w.b) < 1e-6f) return 0;
        const float a[] = {w.a.x, 0, w.a.z};
        const float b[] = {w.b.x, 0, w.b.z};
        query.addSegment(a, b);
    }
    // Recast 1.6.0 dtCrowd::init weights and adaptive sampling pattern.
    const dtObstacleAvoidanceParams params = {
        0.4f, 2.0f, 0.75f, 0.75f, 2.5f, config->horizon, 33, 7, 2, 5
    };
    const float p[] = {self->position.x, 0, self->position.z};
    const float v[] = {self->velocity.x, 0, self->velocity.z};
    const float speed = config->speed;
    const float ratio = speed / std::max(speed, distance({}, self->desired));
    const float d[] = {self->desired.x*ratio, 0, self->desired.z*ratio};
    float candidate[3]{};
    if (query.sampleVelocityAdaptive(p, self->radius, speed, v, d, candidate, &params) <= 0)
        return 0;
    const float norm = std::hypot(candidate[0], candidate[2]);
    if (!std::isfinite(norm)) return 0;
    // The upstream sampler permits a small tolerance above the speed limit.
    const float scale = speed / std::max(speed, norm);
    *result = {candidate[0]*scale, candidate[2]*scale};
    return 1;
}
