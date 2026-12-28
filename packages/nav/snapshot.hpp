// Versioned little-endian recipe. No Detour pointers, padding or native tile bytes.
namespace {
constexpr uint32_t version = 0x314e5342; // BSN1
constexpr uint32_t tagged = 0x324e5342; // BSN2 adds a surface word per triangle
constexpr size_t header = 48;
constexpr size_t limit = header + 2*49152*4 + 16384*4 + 256*40 + 256*24;

std::vector<uint8_t> encode(const Bake& cfg, const float* xyz, size_t n,
    const uint32_t* indices, size_t ni, const Link* links, size_t count,
    const Blocker* boxes, size_t boxCount, const Surface* surfaces) {
    std::vector<uint8_t> bytes;
    bytes.reserve(header + (n+ni)*4 + count*40 + boxCount*24);
    auto word = [&](uint32_t v) {
        for (int i = 0; i < 32; i += 8) bytes.push_back(uint8_t(v >> i));
    };
    auto scalar = [&](float v) {
        uint32_t bits;
        static_assert(sizeof(v) == sizeof(bits));
        std::memcpy(&bits, &v, sizeof(bits));
        word(bits);
    };
    auto point = [&](Position p) { scalar(p.x); scalar(p.y); scalar(p.z); };
    word(surfaces ? tagged : version);
    word(uint32_t(n)); word(uint32_t(ni)); word(uint32_t(count)); word(uint32_t(boxCount));
    scalar(cfg.cell); scalar(cfg.height); scalar(cfg.slope);
    word(cfg.tile); word(cfg.clearance); word(cfg.climb); word(cfg.radius);
    for (size_t i = 0; i < n; ++i) scalar(xyz[i]);
    for (size_t i = 0; i < ni; ++i) word(indices[i]);
    for (size_t i = 0; i < count; ++i) {
        const auto& link = links[i];
        point(link.from); point(link.to); scalar(link.radius);
        word(link.flags); word(link.both); word(link.id);
    }
    for (size_t i = 0; i < boxCount; ++i) {
        point(boxes[i].low); point(boxes[i].high);
    }
    if (surfaces) for (size_t i = 0; i < ni/3; ++i)
        word(uint32_t(surfaces[i].area) | (uint32_t(surfaces[i].flags) << 16));
    return bytes;
}

uint64_t rebuild(const uint8_t* bytes, size_t size, uint64_t old,
                 const Blocker* replacement, size_t replacementCount, int budget = 64, bool selective = false, const Window* window = nullptr, bool heights = false) {
    if (!bytes || size < header || size > limit) return 0;
    size_t pos = 0;
    auto word = [&]() {
        uint32_t value = 0;
        for (int i = 0; i < 32; i += 8) value |= uint32_t(bytes[pos++]) << i;
        return value;
    };
    auto scalar = [&]() {
        const auto bits = word();
        float value;
        std::memcpy(&value, &bits, sizeof(value));
        return value;
    };
    auto point = [&]() { return Position{scalar(), scalar(), scalar()}; };
    const auto kind = word();
    if (kind != version && kind != tagged) return 0;
    const size_t n = word(), ni = word(), count = word(), boxCount = word();
    if (n > 49152 || ni > 49152 || count > 256 || boxCount > 256 ||
        size != header + (kind == tagged ? (ni/3)*4 : 0) + (n+ni)*4 + count*40 + boxCount*24) return 0;
    if (heights && (kind!=tagged || count || boxCount)) return 0;
    const Bake cfg{scalar(), scalar(), scalar(), word(), word(), word(), word()};
    std::vector<float> xyz(n);
    std::vector<uint32_t> indices(ni);
    std::vector<Link> links(count);
    std::vector<Blocker> boxes(boxCount);
    for (auto& v : xyz) v = scalar();
    for (auto& i : indices) i = word();
    for (auto& link : links) link = {point(), point(), scalar(), word(), word(), word()};
    for (auto& box : boxes) box = {point(), point()};
    std::vector<Surface> surfaces(kind == tagged ? ni/3 : 0);
    for (auto& v : surfaces) {
        auto packed = word();
        v = {uint16_t(packed), uint16_t(packed >> 16)};
    }
    return construct(&cfg, xyz.data(), n, indices.data(), ni, links.data(), count,
                     old && !window ? replacement : boxes.data(), old && !window ? replacementCount : boxCount, old, surfaces.empty() ? nullptr : surfaces.data(), budget, selective, window, heights);
}
}

extern "C" uint64_t bs_detour_bake(const Bake* cfg, const float* xyz, size_t n,
    const uint32_t* indices, size_t ni, const Link* links, size_t count) {
    return construct(cfg, xyz, n, indices, ni, links, count, nullptr, 0, 0);
}

extern "C" uint64_t bs_detour_restore(const uint8_t* bytes, size_t size) noexcept try {
    return rebuild(bytes, size, 0, nullptr, 0);
} catch (...) { return 0; }

extern "C" uint32_t bs_detour_snapshot(uint64_t key, uint8_t* bytes, size_t capacity) {
    std::lock_guard<std::mutex> lock(gate);
    const auto slot = lookup(key);
    if (!slot || slot->mesh->closed || slot->mesh->recipe.empty()) return 0;
    for (const auto& tile : slot->mesh->cache) if (!tile) return 0;
    const auto& data = slot->mesh->recipe;
    if (bytes && capacity >= data.size()) std::memcpy(bytes, data.data(), data.size());
    return uint32_t(data.size());
}

static uint64_t update(uint64_t key, const Blocker* boxes, size_t count, uint32_t budget, bool selective) noexcept try {
    if (budget > 64) return 0;
    std::vector<uint8_t> data;
    {
        std::lock_guard<std::mutex> lock(gate);
        const auto slot = lookup(key);
        if (!slot || slot->mesh->closed || slot->mesh->recipe.empty()) return 0;
        data = slot->mesh->recipe;
    }
    return rebuild(data.data(), data.size(), key, boxes, count, int(budget), selective);
} catch (...) { return 0; }

extern "C" uint64_t bs_detour_limited(uint64_t key, const Blocker* boxes, size_t count, uint32_t budget) {
    return update(key,boxes,count,budget,false);
}

extern "C" uint64_t bs_detour_selective(uint64_t key, const Blocker* boxes, size_t count, uint32_t budget) {
    return update(key,boxes,count,budget,true);
}

extern "C" uint64_t bs_detour_obstacles(uint64_t key, const Blocker* boxes, size_t count) {
    return bs_detour_limited(key, boxes, count, 64);
}

extern "C" uint64_t bs_detour_surfaces(const Bake* cfg, const float* xyz, size_t n,
    const uint32_t* indices, size_t ni, const Link* links, size_t count,
    const Surface* surfaces, size_t length) {
    if (!surfaces || length != ni/3) return 0;
    return construct(cfg, xyz, n, indices, ni, links, count, nullptr, 0, 0, surfaces);
}

extern "C" uint64_t bs_detour_window(uint64_t key, const uint8_t* bytes, size_t size,
    const TileCoord* cells, size_t count, uint32_t changes) noexcept try {
    if (!cells || !count || count>64 || changes>64) return 0;
    const Window window{cells,count,changes};
    if (!key) return rebuild(bytes,size,0,nullptr,0,int(changes),false,&window);
    if (size) return 0;
    std::vector<uint8_t> recipe;
    {
        std::lock_guard<std::mutex> lock(gate);
        auto* slot=lookup(key);
        if (!slot || slot->mesh->closed || slot->mesh->recipe.empty()) return 0;
        recipe=slot->mesh->recipe;
    }
    return rebuild(recipe.data(),recipe.size(),key,nullptr,0,int(changes),false,&window);
} catch (...) { return 0; }

extern "C" uint64_t bs_detour_heights(uint64_t key, const uint8_t* bytes, size_t size,
    uint32_t budget) noexcept try {
    if (!key || budget>64) return 0;
    return rebuild(bytes,size,key,nullptr,0,int(budget),false,nullptr,true);
} catch (...) { return 0; }

extern "C" uint64_t bs_detour_keep_heights(uint64_t key, const uint8_t* bytes, size_t size,
    uint32_t budget) noexcept try {
    if (!key || budget>64) return 0;
    return rebuild(bytes,size,key,nullptr,0,int(budget),true,nullptr,true);
} catch (...) { return 0; }
