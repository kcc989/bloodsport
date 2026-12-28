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

#define BEGIN(p, limit) bs_files_begin(id, (const uint8_t *)(p), sizeof(p)-1, limit)

static int64_t poll_chunk(uint32_t token, uint8_t *dst, size_t capacity) {
    for (int i = 0; i < 5000; ++i) {
        int64_t n = bs_files_poll(token, dst, capacity);
        if (n != -7) return n;
        nanosleep(&(struct timespec){0, 1000000}, NULL);
    }
    assert(0 && "worker stalled");
    return -1;
}

static void expect_terminal(int64_t token, int64_t expected) {
    uint8_t byte = 99;
    assert(token > 0 && poll_chunk(token, &byte, 1) == expected);
    assert(bs_files_cancel(token) == 1);
    assert(bs_files_poll(token, &byte, 1) == expected && byte == 99);
    assert(bs_files_release(token) == 1);
    assert(bs_files_poll(token, &byte, 1) == -5 && bs_files_release(token) == -5);
}

static void streams(uint32_t id) {
    uint8_t dst[3071];
    const size_t size = 164001;
    FILE *f = fopen("moved/large", "wb");
    assert(f);
    for (size_t i = 0; i < size; ++i) assert(fputc((uint8_t)i, f) >= 0);
    assert(!fclose(f));
    assert(BEGIN("../outside", size) == -2);
    expect_terminal(BEGIN("empty", 0), 0);
    expect_terminal(BEGIN("link", size), -4);
    expect_terminal(BEGIN("alias/key", size), -4);
    expect_terminal(BEGIN("pipe", size), -4);
    expect_terminal(BEGIN("missing", size), -3);
    expect_terminal(BEGIN("large", size-1), -9);

    // Drain only one byte so the worker must remain on its first chunk.
    // Growth must not silently publish the old length as successful EOF.
    int64_t changed = BEGIN("large", size);
    assert(changed > 0 && poll_chunk(changed, dst, 1) == 1);
    f = fopen("moved/large", "ab");
    assert(f && fputc(42, f) == 42 && !fclose(f));
    int64_t status;
    size_t staged = 1;
    while ((status = poll_chunk(changed, dst, sizeof dst)) > 0)
        staged += (size_t)status;
    assert(status == -12 && staged <= 65536);
    expect_terminal(changed, -12);
    expect_terminal(BEGIN("large", size), -9);
    assert(!truncate("moved/large", size));

    #define AT(limit, off) bs_files_begin_at(id, (const uint8_t *)"large", 5, limit, off)
    expect_terminal(AT(size, size), 0);
    expect_terminal(AT(size, size+1), -14);
    expect_terminal(AT(size, UINT64_MAX), -14);
    expect_terminal(AT(size-1, size), -9);
    int64_t tail = AT(size, size-7);
    assert(tail>0 && poll_chunk(tail,dst,sizeof dst)==7);
    for (int i=0;i<7;i++) assert(dst[i]==(uint8_t)(size-7+i));
    expect_terminal(tail,0);
    tail = AT(size, 3);
    assert(tail>0 && poll_chunk(tail,dst,1)==1 && dst[0]==3);
    assert(bs_files_cancel(tail)==1);
    expect_terminal(tail,-8);

    uint32_t jobs[8];
    for (int i = 0; i < 8; ++i) {
        int64_t token = BEGIN("large", size);
        assert(token > 0);
        jobs[i] = (uint32_t)token;
    }
    assert(BEGIN("large", size) == -1);
    assert(poll_chunk(jobs[0], dst, 1) == 1);
    assert(bs_files_cancel(jobs[0]) == 1);
    expect_terminal(jobs[0], -8);
    for (int i = 1; i < 8; ++i) assert(bs_files_release(jobs[i]) == 1);
    for (int i = 0; i < 160; ++i) {
        int64_t token = BEGIN("large", size);
        assert(token > 0 && bs_files_cancel(token) == 1);
        expect_terminal(token, -8);
    }
    uint8_t key[] = "large";
    int64_t fresh = BEGIN(key, size);
    memset(key, 0, sizeof key);
    assert(fresh > 0 && bs_files_close(id) == 1);
    assert(bs_files_cancel(jobs[0]) == -5 && BEGIN("large", size) == -5);
    assert(bs_files_poll(fresh, dst, 0) == -1);
    size_t total = 0;
    for (;;) {
        int64_t n = poll_chunk(fresh, dst, sizeof dst);
        assert(n >= 0 && (size_t)n <= sizeof dst);
        if (!n) break;
        for (int64_t i = 0; i < n; ++i) assert(dst[i] == (uint8_t)total++);
    }
    assert(total == size);
    expect_terminal(fresh, 0);
    puts("Async asset read: cancellation, restart, bounded slots and 164001 bytes verified");
}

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
    streams(id);
    assert(bs_files_close(id) == -5);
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
