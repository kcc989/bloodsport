// Bake a small route with the actual SDK Detour bridge for either host.
#include <cstdint>
#include <cstdio>
struct Point { float x, z; };
extern "C" int32_t bs_detour_path(uint32_t, uint32_t, const uint16_t*, size_t,
    uint16_t, uint16_t, const Point*, const Point*, Point*, size_t) noexcept;

int main() {
    uint16_t cells[35];
    for (int z=0; z<5; ++z)
        for (int x=0; x<7; ++x)
            cells[z*7+x] = !((x==2 && z>0) || (x==4 && z<4));
    Point a{0.5,3.5}, b{6.5,1.5}, corners[32];
    int n = bs_detour_path(7,5,cells,35,1,0,&a,&b,corners,32);
    if (n < 4 || n > 32) return 1;
    return fwrite(corners,sizeof(Point),n,stdout) == size_t(n) ? 0 : 1;
}
