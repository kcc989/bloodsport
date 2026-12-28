// Linux control run without Python workers, browser automation or growing traces.
#include <assert.h>
#include <stdbool.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
#include <malloc.h>

#include "regions.h"

#ifndef LEAK_CHECK
static void report(const char *phase, unsigned sessions) {
    FILE *f = fopen("/proc/self/smaps_rollup", "r");
    assert(f);
    char line[256];
    size_t rss = 0;
    while (fgets(line, sizeof line, f)) {
        if (sscanf(line, "Rss: %zu kB", &rss) == 1) break;
    }
    fclose(f);
    assert(rss);
    struct mallinfo2 m = mallinfo2();
    printf("%s sessions=%u rss=%zu allocated=%zu free=%zu mapped=%zu\n",
           phase, sessions, rss*1024, m.uordblks, m.fordblks, m.hblkhd);
}
#endif

int main(void) {
    uint32_t crcs[5];
    uint8_t data[700];
    float reference[64], trace[64];
    assert(fread(crcs, sizeof crcs, 1, stdin) == 1);
    assert(fread(data, sizeof data, 1, stdin) == 1);
    assert(getchar() == EOF);
    assert(blood_thread_enter() == 0);
    for (unsigned i = 1; i <= 128; ++i) {
        uint32_t key = region_chunks(crcs, 5, data, sizeof data, trace, 64);
        assert(key && region_steps(key) && region_close(key));
        assert(!region_steps(key) && !region_close(key));
        if (i == 1) memcpy(reference, trace, sizeof trace);
        assert(!memcmp(reference, trace, sizeof trace));
#ifndef LEAK_CHECK
        if (i == 1 || i % 16 == 0) report("control", i);
#endif
    }
    blood_thread_leave();
#ifndef LEAK_CHECK
    report("leave", 128);
    malloc_trim(0);
    report("trim", 128);
#endif
    return 0;
}
