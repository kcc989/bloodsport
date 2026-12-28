#define _POSIX_C_SOURCE 200809L
#include "files.h"

#if defined(__linux__) || defined(__APPLE__)
#include <errno.h>
#include <fcntl.h>
#include <stdlib.h>
#include <string.h>
#include <sys/stat.h>
#include <unistd.h>
// Unmodified helpers from Bloodshot src/project_posix.h. See BLOODSHOT-LICENSE.
#include "project_read.h"
#endif

#if defined(BS_PROJ_NOFOLLOW) && BS_PROJ_NOFOLLOW
typedef struct { uint32_t id; int fd; } Root;
static Root roots[32];
static uint32_t next_root = 1;

static Root *lookup_root(uint32_t id) {
    for (size_t i = 0; i < 32; ++i)
        if (roots[i].id == id) return &roots[i];
    return NULL;
}

static int64_t failure(int64_t code) {
    if (code == BS_PERR_NOENT) return -3;
    if (code == BS_PERR_ACCES || code == BS_PERR_LOOP || code == BS_PERR_NOTDIR) return -4;
    return -1;
}

int64_t bs_files_root(const uint8_t *path, size_t len) {
    if (!path || !len || len > 4096 || memchr(path, 0, len)) return -2;
    Root *slot = lookup_root(0);
    if (!next_root || !slot) return -1;
    int64_t fd = bs_proj_dir_open(-1, path, len);
    if (fd < 0) return failure(fd);
    *slot = (Root){next_root++, (int)fd};
    return slot->id;
}

int32_t bs_files_close(uint32_t id) {
    Root *slot = lookup_root(id);
    if (!id || !slot) return -5;
    slot->id = 0;
    return bs_proj_fd_close(slot->fd) == 0 ? 1 : -1;
}

static int64_t read_regular(int fd, uint8_t *out, size_t capacity) {
    struct stat info;
    if (fstat(fd, &info)) return -1;
    if (!S_ISREG(info.st_mode)) return -4;
    if (info.st_size < 0 || info.st_size > INT64_MAX - 16) return -1;
    if ((uint64_t)info.st_size > SIZE_MAX) return -1;
    size_t size = (size_t)info.st_size;
    if (size > capacity) return -16 - (int64_t)size;
    size_t used = 0;
    while (used < size) {
        size_t chunk = size - used;
        if (chunk > 65536) chunk = 65536;
        ssize_t n = read(fd, out + used, chunk);
        if (n < 0 && errno == EINTR) continue;
        if (n <= 0) return -1;
        used += (size_t)n;
    }
    return (int64_t)used;
}

int64_t bs_files_read(uint32_t id, const uint8_t *name, size_t len, uint8_t *out, size_t capacity) {
    Root *root = lookup_root(id);
    if (!id || !root) return -5;
    if (!name || !len || len > 4096 || (capacity && !out)) return -2;
    // Validate the entire key before opening any component.
    size_t start = 0;
    for (size_t i = 0; i <= len; ++i) {
        if (i < len && name[i] != '/') {
            if (!name[i] || name[i] == '\\' || name[i] == ':') return -2;
            continue;
        }
        size_t n = i - start;
        if (!n || n > 255 || (n == 1 && name[start] == '.') ||
            (n == 2 && !memcmp(name + start, "..", 2))) return -2;
        start = i + 1;
    }
    int dir = root->fd;
    start = 0;
    for (size_t i = 0; i <= len; ++i) {
        if (i < len && name[i] != '/') continue;
        int64_t next = i == len ? bs_proj_dir_open_file(dir, name + start, i - start, 0)
                                : bs_proj_dir_open(dir, name + start, i - start);
        if (dir != root->fd) bs_proj_fd_close(dir);
        if (next < 0) return failure(next);
        dir = (int)next;
        start = i + 1;
    }
    int64_t result = read_regular(dir, out, capacity);
    bs_proj_fd_close(dir);
    return result;
}
#else
int64_t bs_files_root(const uint8_t *path, size_t len) {
    (void)path; (void)len; return -6;
}
int64_t bs_files_read(uint32_t id, const uint8_t *name, size_t len, uint8_t *out, size_t capacity) {
    (void)id; (void)name; (void)len; (void)out; (void)capacity; return -6;
}
int32_t bs_files_close(uint32_t id) { (void)id; return -6; }
#endif
