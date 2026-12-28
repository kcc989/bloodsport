#if defined(__APPLE__) && defined(O_NOFOLLOW_ANY)
#define BS_PROJ_NOFOLLOW O_NOFOLLOW_ANY
#elif defined(O_NOFOLLOW)
#define BS_PROJ_NOFOLLOW O_NOFOLLOW
#else
#define BS_PROJ_NOFOLLOW 0
#endif

// Portable negative error codes shared with src/project/os_bridge.blood.
enum {
    BS_PERR_NOENT = -1001,
    BS_PERR_EXIST = -1002,
    BS_PERR_LOOP = -1003,
    BS_PERR_NOTDIR = -1004,
    BS_PERR_ISDIR = -1005,
    BS_PERR_ACCES = -1006,
    BS_PERR_NOTEMPTY = -1007,
    BS_PERR_NOSYS = -1008,
    BS_PERR_INVAL = -1009,
    BS_PERR_CONNREFUSED = -1010,
    BS_PERR_PIPE = -1011,
    BS_PERR_AGAIN = -1012,
};

static inline int32_t bs_proj_errno(int e) {
    switch (e) {
        case ENOENT: return BS_PERR_NOENT;
        case EEXIST: return BS_PERR_EXIST;
        case ELOOP: return BS_PERR_LOOP;
        case ENOTDIR: return BS_PERR_NOTDIR;
        case EISDIR: return BS_PERR_ISDIR;
        case EACCES:
        case EPERM: return BS_PERR_ACCES;
        case ENOTEMPTY: return BS_PERR_NOTEMPTY;
        case ENOSYS: return BS_PERR_NOSYS;
        case EINVAL: return BS_PERR_INVAL;
        case ECONNREFUSED: return BS_PERR_CONNREFUSED;
        case EPIPE:
        case ECONNRESET: return BS_PERR_PIPE;
        case EAGAIN: return BS_PERR_AGAIN;
        default: return (int32_t)(-2000 - (e > 0 ? e : 0));
    }
}

static inline int bs_proj_free_errno(void *p) {
    int e = errno;
    free(p);
    return e;
}

static inline char *bs_proj_cstr(const uint8_t *p, uint64_t n) {
    if (n > (1uLL << 20)) return NULL;
    if (n > 0 && (!p || memchr(p, 0, (size_t)n) != NULL)) return NULL;
    char *s = (char *)malloc((size_t)n + 1u);
    if (!s) return NULL;
    if (n > 0) memcpy(s, p, (size_t)n);
    s[n] = '\0';
    return s;
}

static inline int64_t bs_proj_dir_open(int32_t parent_fd, const uint8_t *path, uint64_t n) {
    char *s = bs_proj_cstr(path, n);
    if (!s) return BS_PERR_INVAL;
    int flags = O_RDONLY | O_DIRECTORY | O_CLOEXEC | BS_PROJ_NOFOLLOW;
    int fd = parent_fd < 0 ? open(s, flags) : openat(parent_fd, s, flags);
    int e = bs_proj_free_errno(s);
    return fd >= 0 ? (int64_t)fd : (int64_t)bs_proj_errno(e);
}

static inline int32_t bs_proj_fd_close(int32_t fd) {
    if (fd < 0) return 0;
    return close(fd) == 0 ? 0 : bs_proj_errno(errno);
}

static inline int64_t bs_proj_dir_open_file(int32_t dir_fd, const uint8_t *name, uint64_t n, uint32_t create_excl) {
    char *s = bs_proj_cstr(name, n);
    if (!s) return BS_PERR_INVAL;
    int flags = create_excl
        ? (O_WRONLY | O_CREAT | O_EXCL | O_CLOEXEC | BS_PROJ_NOFOLLOW)
        : (O_RDONLY | O_NONBLOCK | O_CLOEXEC | BS_PROJ_NOFOLLOW);
    int fd = dir_fd < 0 ? open(s, flags, 0600) : openat(dir_fd, s, flags, 0600);
    int e = bs_proj_free_errno(s);
    return fd >= 0 ? (int64_t)fd : (int64_t)bs_proj_errno(e);
}
