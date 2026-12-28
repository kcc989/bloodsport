#define _POSIX_C_SOURCE 200809L
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
#include <time.h>
#include "files.h"

#define ROOT(p) bs_files_root((const uint8_t *)(p), strlen(p))
#define READ(p) bs_files_read(id, (const uint8_t *)(p), sizeof(p)-1, dst, sizeof dst)

int main(void) {
    assert(mkdir("assets", 0700) == 0 && mkdir("assets/sub", 0700) == 0);
    FILE *f = fopen("assets/sub/key", "wb");
    assert(f && fwrite("x\0yz", 1, 4, f) == 4 && !fclose(f));
    f = fopen("assets/empty", "wb");
    assert(f && !fclose(f));
    assert(!symlink("sub", "assets/alias"));
    assert(!symlink("../outside", "assets/link"));
    assert(!symlink("assets", "mount-link"));
    assert(!mkfifo("assets/pipe", 0600));
    f = fopen("outside", "wb");
    assert(f && fwrite("secret", 1, 6, f) == 6 && !fclose(f));
    assert(ROOT("mount-link") == -4);
    uint32_t id = (uint32_t)ROOT("assets");
    uint8_t dst[8] = {99};
    assert(id && bs_files_read(id, (const uint8_t *)"sub/key", 7, dst, 3) == -20);
    assert(dst[0] == 99);
    assert(READ("empty") == 0);
    assert(READ("missing") == -3);
    assert(READ("sub") == -4 && READ("pipe") == -4);
    assert(READ("link") == -4 && READ("alias/key") == -4);
    assert(READ("../outside") == -2 && READ("sub/../empty") == -2);
    assert(READ("/outside") == -2 && READ("sub//key") == -2 && READ("sub/") == -2);
    assert(READ("sub/./key") == -2 && READ("empty\0key") == -2);
    assert(READ("sub\\key") == -2 && READ("C:outside") == -2);
    // Renaming the directory cannot retarget an existing token.
    assert(!rename("assets", "moved") && !mkdir("assets", 0700));
    struct timespec start, end;
    assert(clock_gettime(CLOCK_MONOTONIC, &start) == 0);
    for (int i = 0; i < 2000; ++i) {
        assert(READ("sub/key") == 4 && !memcmp(dst, "x\0yz", 4));
        assert(READ("sub/missing") == -3);
    }
    assert(clock_gettime(CLOCK_MONOTONIC, &end) == 0);
    double elapsed = (end.tv_sec - start.tv_sec) * 1e9 + (end.tv_nsec - start.tv_nsec);
    printf("Nested asset reads (one 4-byte hit + one miss) %.0f ns/pair\n", elapsed / 2000);
    assert(bs_files_close(id) == 1 && bs_files_close(id) == -5);
    assert(READ("sub/key") == -5);
    uint32_t ids[32];
    for (int i = 0; i < 32; ++i) {
        int64_t token = ROOT("moved");
        assert(token > 0 && token != id);
        ids[i] = (uint32_t)token;
    }
    assert(ROOT("moved") == -1 && READ("empty") == -5);
    for (int i = 0; i < 32; ++i) assert(bs_files_close(ids[i]) == 1);
}
