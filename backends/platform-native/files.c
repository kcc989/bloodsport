#if defined(__linux__) && !defined(_GNU_SOURCE)
#define _GNU_SOURCE
#endif
#if defined(__APPLE__) && defined(BS_EXPERIMENTAL_APPLE_REPLACE)
#define _DARWIN_C_SOURCE
#endif
#define _POSIX_C_SOURCE 200809L
#include "files.h"

#if defined(__linux__) || defined(__APPLE__)
#include <errno.h>
#include <pthread.h>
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

// Compare the open file, never the potentially replaced pathname. Atomic
// replacement may change link count and ctime without changing these bytes.
static int check_read_version(int fd, const struct stat *before) {
    struct stat after;
    if (fstat(fd, &after)) return -1;
    if (after.st_size != before->st_size) return -12;
#if defined(__APPLE__) && defined(_DARWIN_C_SOURCE)
    struct timespec a = before->st_mtimespec, b = after.st_mtimespec;
#elif defined(__APPLE__)
    struct timespec a = {before->st_mtime, before->st_mtimensec};
    struct timespec b = {after.st_mtime, after.st_mtimensec};
#else
    struct timespec a = before->st_mtim, b = after.st_mtim;
#endif
    return a.tv_sec == b.tv_sec && a.tv_nsec == b.tv_nsec ? 0 : -12;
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
        if (n <= 0) return check_read_version(fd, &info) == -12 ? -12 : -1;
        used += (size_t)n;
    }
    int status = check_read_version(fd, &info);
    return status ? status : (int64_t)used;
}

static int validate_key(const uint8_t *name, size_t len) {
    if (!name || !len || len > 4096) return -2;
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
    return 0;
}

static int open_key(int root_fd, const uint8_t *name, size_t len) {
    int dir = root_fd;
    size_t start = 0;
    for (size_t i = 0; i <= len; ++i) {
        if (i < len && name[i] != '/') continue;
        int64_t next = i == len ? bs_proj_dir_open_file(dir, name + start, i - start, 0)
                                : bs_proj_dir_open(dir, name + start, i - start);
        if (dir != root_fd) bs_proj_fd_close(dir);
        if (next < 0) return failure(next);
        dir = (int)next;
        start = i + 1;
    }
    return dir;
}

int64_t bs_files_read(uint32_t id, const uint8_t *name, size_t len, uint8_t *out, size_t capacity) {
    Root *root = lookup_root(id);
    if (!id || !root) return -5;
    if (validate_key(name, len) || (capacity && !out)) return -2;
    int dir = open_key(root->fd, name, len);
    if (dir < 0) return dir;
    int64_t result = read_regular(dir, out, capacity);
    bs_proj_fd_close(dir);
    return result;
}

// One producer and one main-thread consumer per slot. While status is pending
// the producer may write data outside the mutex. Only positive status permits
// the consumer to read data. Cancellation always wins over late publication.
enum { PENDING = -7, CANCELLED = -8, TOO_LARGE = -9, SLOTS = 8 };
typedef struct {
    uint32_t token;
    int dir;
    uint8_t name[4096], data[65536];
    size_t len, offset;
    uint64_t limit, start;
    pthread_t thread;
    pthread_mutex_t lock;
    pthread_cond_t drained;
    int status;
} Stream;
static Stream streams[SLOTS];
static uint32_t next_token = 1;

static Stream *lookup(uint32_t token) {
    for (size_t i = 0; i < SLOTS; ++i)
        if (streams[i].token == token) return &streams[i];
    return NULL;
}

static int produce(Stream *s, int fd) {
    struct stat info;
    if (fstat(fd, &info) || info.st_size < 0) return -1;
    if (!S_ISREG(info.st_mode)) return -4;
    uint64_t remaining = (uint64_t)info.st_size;
    if (remaining > s->limit) return TOO_LARGE;
    if (s->start > remaining) return -14;
    // Full file size fits off_t. Never cast an unchecked caller offset.
    if (s->start && lseek(fd, (off_t)s->start, SEEK_SET) != (off_t)s->start) return -1;
    remaining -= s->start;
    while (remaining) {
        size_t want = remaining > sizeof s->data ? sizeof s->data : (size_t)remaining;
        ssize_t n = read(fd, s->data, want);
        if (n < 0 && errno == EINTR) continue;
        int status = check_read_version(fd, &info);
        if (status) return status;
        if (n <= 0) return -1;
        remaining -= (uint64_t)n;
        pthread_mutex_lock(&s->lock);
        if (s->status == PENDING) {
            s->offset = 0;
            s->status = (int)n;
            while (s->status > 0) pthread_cond_wait(&s->drained, &s->lock);
        }
        int stopped = s->status == CANCELLED;
        pthread_mutex_unlock(&s->lock);
        if (stopped) return CANCELLED;
    }
    // The final staged chunk may have waited for its consumer for many frames.
    return check_read_version(fd, &info);
}

static void *worker(void *arg) {
    Stream *s = arg;
    int fd = open_key(s->dir, s->name, s->len);
    bs_proj_fd_close(s->dir);
    int result = fd < 0 ? fd : produce(s, fd);
    if (fd >= 0) bs_proj_fd_close(fd);
    pthread_mutex_lock(&s->lock);
    if (s->status == PENDING) s->status = result;
    pthread_mutex_unlock(&s->lock);
    return NULL;
}

int64_t bs_files_begin(uint32_t id, const uint8_t *name, size_t len, uint64_t limit) {
    return bs_files_begin_at(id, name, len, limit, 0);
}

int64_t bs_files_begin_at(uint32_t id, const uint8_t *name, size_t len, uint64_t limit, uint64_t start) {
    Root *root = lookup_root(id);
    if (!id || !root) return -5;
    if (validate_key(name, len)) return -2;
    Stream *s = lookup(0);
    if (!s || !next_token) return -1;
    s->dir = fcntl(root->fd, F_DUPFD_CLOEXEC, 0);
    if (s->dir < 0) return -1;
    memcpy(s->name, name, len);
    s->len = len;
    s->limit = limit;
    s->start = start;
    s->status = PENDING;
    if (pthread_mutex_init(&s->lock, NULL)) goto close_dir;
    if (pthread_cond_init(&s->drained, NULL)) goto destroy_lock;
    if (pthread_create(&s->thread, NULL, worker, s)) goto destroy_cond;
    s->token = next_token++;
    return s->token;
destroy_cond:
    pthread_cond_destroy(&s->drained);
destroy_lock:
    pthread_mutex_destroy(&s->lock);
close_dir:
    bs_proj_fd_close(s->dir);
    return -1;
}

int64_t bs_files_poll(uint32_t token, uint8_t *out, size_t capacity) {
    Stream *s = lookup(token);
    if (!token || !s) return -5;
    if (!capacity || !out) return -1;
    pthread_mutex_lock(&s->lock);
    int result = s->status;
    if (result > 0) {
        if (capacity < (size_t)result) result = (int)capacity;
        memcpy(out, s->data + s->offset, (size_t)result);
        s->offset += (size_t)result;
        s->status -= result;
        if (!s->status) {
            s->status = PENDING;
            pthread_cond_signal(&s->drained);
        }
    }
    pthread_mutex_unlock(&s->lock);
    return result;
}

int32_t bs_files_cancel(uint32_t token) {
    Stream *s = lookup(token);
    if (!token || !s) return -5;
    pthread_mutex_lock(&s->lock);
    if (s->status == PENDING || s->status > 0) {
        s->status = CANCELLED;
        pthread_cond_signal(&s->drained);
    }
    pthread_mutex_unlock(&s->lock);
    return 1;
}

int32_t bs_files_release(uint32_t token) {
    if (bs_files_cancel(token) != 1) return -5;
    Stream *s = lookup(token);
    if (pthread_join(s->thread, NULL)) return -1;
    pthread_cond_destroy(&s->drained);
    pthread_mutex_destroy(&s->lock);
    s->token = 0;
    return 1;
}
#elif defined(_WIN32)
#include "files_windows.h"
#else
int64_t bs_files_root(const uint8_t *path, size_t len) {
    (void)path; (void)len; return -6;
}
int64_t bs_files_read(uint32_t id, const uint8_t *name, size_t len, uint8_t *out, size_t capacity) {
    (void)id; (void)name; (void)len; (void)out; (void)capacity; return -6;
}
int32_t bs_files_close(uint32_t id) { (void)id; return -6; }
int64_t bs_files_begin(uint32_t id, const uint8_t *name, size_t len, uint64_t limit) {
    (void)id; (void)name; (void)len; (void)limit; return -6;
}
int64_t bs_files_poll(uint32_t token, uint8_t *out, size_t capacity) {
    (void)token; (void)out; (void)capacity; return -6;
}
int32_t bs_files_cancel(uint32_t token) { (void)token; return -6; }
int32_t bs_files_release(uint32_t token) { (void)token; return -6; }
#endif

#if !defined(BS_PROJ_NOFOLLOW) || !BS_PROJ_NOFOLLOW
int64_t bs_files_begin_at(uint32_t id, const uint8_t *name, size_t len, uint64_t limit, uint64_t start) {
    if (!start) return bs_files_begin(id, name, len, limit);
    return -6;
}
#endif

#if (defined(__linux__) || (defined(__APPLE__) && defined(BS_EXPERIMENTAL_APPLE_REPLACE))) && BS_PROJ_NOFOLLOW
static int output_parent(const uint8_t *path,size_t len,char leaf[256]) {
    if (!path || len<2 || len>4096 || path[0]!='/' || validate_key(path+1,len-1)) return -2;
    int dir = (int)bs_proj_dir_open(-1,path,1);
    if (dir<0) return failure(dir);
    size_t start=1;
    for (size_t i=1; i<len; ++i) {
        if (path[i]!='/') continue;
        int next=(int)bs_proj_dir_open(dir,path+start,i-start);
        bs_proj_fd_close(dir);
        if (next<0) return failure(next);
        start=i+1;
        dir=next;
    }
    memcpy(leaf,path+start,len-start);
    leaf[len-start]=0;
    return dir;
}

static int write_output(int file,const uint8_t *data,size_t len) {
    size_t sent=0;
    while (sent<len) {
        ssize_t n=write(file,data+sent,len-sent);
        if (n<0 && errno==EINTR) continue;
        if (n<=0) return -1;
        sent+=(size_t)n;
    }
    if (fsync(file)) return -1;
    return 0;
}
#include "replace_posix.h"
#else
int32_t bs_files_replace_available(void) { return 0; }
int64_t bs_files_replace_choose(const uint8_t *path,size_t len) {
    (void)path; (void)len; return -6;
}
int64_t bs_files_replace_read(uint32_t id,uint8_t *dst,size_t cap) {
    (void)id; (void)dst; (void)cap; return -6;
}
int32_t bs_files_replace_discard(uint32_t id) { (void)id; return -6; }
int64_t bs_files_replace_finish(uint32_t id,const uint8_t *data,size_t len) {
    (void)id; (void)data; (void)len; return -6;
}
#endif

#if defined(__linux__) && defined(O_TMPFILE) && defined(AT_EMPTY_PATH) && BS_PROJ_NOFOLLOW
// Anonymous staging, with no visible temporary name or replacement operation.
// Reuse the pinned no-follow directory and close helpers from project_read.h.
typedef struct {
    uint32_t id;
    int parent, file;
    char leaf[256];
} Save;
static Save saves[8];
static uint32_t next_save = 1;

static Save *save_slot(uint32_t id) {
    for (size_t i=0; i<8; ++i) if (saves[i].id==id) return &saves[i];
    return NULL;
}

static int save_errno(int e) {
    switch (e) {
    case EEXIST: return -11;
    case ENOENT: case EOPNOTSUPP: case EINVAL: case ENOSYS: case EISDIR: return -6;
    case EACCES: case EPERM: case EROFS: return -4;
    default: return -1;
    }
}

int32_t bs_files_save_available(void) { return 1; }

int64_t bs_files_save_choose(const uint8_t *path, size_t len) {
    Save *s = save_slot(0);
    if (!s || !next_save) return -7;
    int dir = output_parent(path,len,s->leaf);
    if (dir<0) return dir;
    int fd=openat(dir,".",O_TMPFILE | O_WRONLY | O_CLOEXEC,0600);
    if (fd<0) {
        int code=save_errno(errno);
        bs_proj_fd_close(dir);
        return code;
    }
    s->file=fd;
    s->parent=dir;
    s->id=next_save++;
    return s->id;
}

int32_t bs_files_save_discard(uint32_t id) {
    Save *s=save_slot(id);
    if (!id || !s) return -5;
    s->id=0;
    int a=bs_proj_fd_close(s->file);
    int b=bs_proj_fd_close(s->parent);
    return !a && !b ? 1 : -1;
}

static int64_t publish(Save *s,const uint8_t *data,size_t len) {
    if (len>16777216) return -9;
    if (len && !data) return -2;
    if (write_output(s->file,data,len)) return -1;
    // Commit point. The destination must still be absent, including symlinks.
    if (linkat(s->file,"",s->parent,s->leaf,AT_EMPTY_PATH)) return save_errno(errno);
    return (int64_t)len;
}

int64_t bs_files_save_finish(uint32_t id,const uint8_t *data,size_t len) {
    Save *s=save_slot(id);
    if (!id || !s) return -5;
    int64_t result=publish(s,data,len);
    bs_files_save_discard(id);
    return result;
}
#else
int32_t bs_files_save_available(void) { return 0; }
int64_t bs_files_save_choose(const uint8_t *path, size_t len) {
    (void)path; (void)len; return -6;
}
int32_t bs_files_save_discard(uint32_t id) { (void)id; return -6; }
int64_t bs_files_save_finish(uint32_t id,const uint8_t *data,size_t len) {
    (void)id; (void)data; (void)len; return -6;
}
#endif
