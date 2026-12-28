// Application-local synchronous ABI. The captured thread owns the entire step.
#include <stdint.h>
#include <time.h>

static _Thread_local uint64_t stamps[16];
static _Thread_local uint32_t count;

uint32_t bs_profile_mark(uint32_t slot) {
    struct timespec now;
    if (slot != count || slot >= 16 || clock_gettime(CLOCK_MONOTONIC, &now)) {
        count = 17; // Latch invalid order or overflow until explicit reset.
        return 0;
    }
    stamps[count++] = (uint64_t)now.tv_sec * 1000000000 + now.tv_nsec;
    return 1;
}

uint64_t bs_profile_sample(uint32_t slot) {
    if (slot == 17) count = 0;
    if (slot == 16) return count;
    return slot < 16 && slot < count ? stamps[slot] - stamps[0] : 0;
}
