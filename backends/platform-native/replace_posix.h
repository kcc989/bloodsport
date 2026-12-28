// Included by files.c after the pinned no-follow directory helpers.
// Trusted directory, cooperating writers. Exchange is atomic, not an inode CAS.
#include <stdio.h>
#include <sys/file.h>
#include <sys/random.h>

typedef struct {
    uint32_t id;
    int parent, original, inspected;
    char leaf[256];
    struct stat before;
} Replacement;
static Replacement replacements[8];
static uint32_t next_replacement = 1;

static Replacement *replacement_slot(uint32_t id) {
    for (size_t i=0; i<8; ++i) if (replacements[i].id==id) return &replacements[i];
    return NULL;
}

static int same_file(const struct stat *a,const struct stat *b) {
    return a->st_dev==b->st_dev && a->st_ino==b->st_ino;
}

static int unchanged(const Replacement *r) {
    struct stat current;
    if (fstatat(r->parent,r->leaf,&current,AT_SYMLINK_NOFOLLOW)) return 0;
    const struct stat *old=&r->before;
    if (!same_file(old,&current) || old->st_size!=current.st_size || current.st_nlink!=1) return 0;
#if defined(__APPLE__)
    return old->st_ctimespec.tv_sec==current.st_ctimespec.tv_sec &&
           old->st_ctimespec.tv_nsec==current.st_ctimespec.tv_nsec;
#else
    return old->st_ctim.tv_sec==current.st_ctim.tv_sec && old->st_ctim.tv_nsec==current.st_ctim.tv_nsec;
#endif
}

int32_t bs_files_replace_available(void) { return 1; }

int64_t bs_files_replace_choose(const uint8_t *path,size_t len) {
    Replacement *r=replacement_slot(0);
    if (!r || !next_replacement) return -7;
    int dir=output_parent(path,len,r->leaf);
    if (dir<0) return dir;
    struct stat original;
    int error=-4;
    int fd=-1;
    if (fstatat(dir,r->leaf,&original,AT_SYMLINK_NOFOLLOW)) {
        if (errno==ENOENT) error=-3;
        goto reject;
    }
    if (!S_ISREG(original.st_mode) || original.st_nlink!=1 ||
        original.st_uid!=geteuid() || !(original.st_mode&S_IWUSR)) goto reject;
    fd=openat(dir,r->leaf,O_RDWR|O_NONBLOCK|O_CLOEXEC|O_NOFOLLOW);
    if (fd<0) goto reject;
    if (flock(fd,LOCK_EX|LOCK_NB)) {
        if (errno==EWOULDBLOCK) error=-7;
        goto reject;
    }
    if (fstat(fd,&r->before) || !same_file(&original,&r->before)) goto reject;
    if (r->before.st_size<0 || r->before.st_size>16777216) { error=-9; goto reject; }
    r->parent=dir;
    r->original=fd;
    r->inspected=0;
    r->id=next_replacement++;
    return r->id;
reject:
    bs_proj_fd_close(fd);
    bs_proj_fd_close(dir);
    return error;
}

int64_t bs_files_replace_read(uint32_t id,uint8_t *dst,size_t cap) {
    Replacement *r=replacement_slot(id);
    if (!id || !r || r->inspected) return -5;
    if (cap>16777216 || (uint64_t)r->before.st_size>cap) return -9;
    if (cap && !dst) return -2;
    if (!unchanged(r)) return -12;
    int64_t got=read_regular(r->original,dst,cap);
    if (got!=r->before.st_size || !unchanged(r)) return -12;
    r->inspected=1;
    return got;
}

int32_t bs_files_replace_discard(uint32_t id) {
    Replacement *r=replacement_slot(id);
    if (!id || !r) return -5;
    r->id=0;
    int a=bs_proj_fd_close(r->original);
    int b=bs_proj_fd_close(r->parent);
    return !a && !b ? 1 : -1;
}

static int64_t replace_output(Replacement *r,const uint8_t *bytes,size_t n) {
    if (!r->inspected) return -4;
    if (n>16777216) return -9;
    if (n && !bytes) return -2;
    if (!unchanged(r)) return -12;
    char tmp[]=".bs-stage-00000000000000000000000000000000";
    uint8_t nonce[16];
    if (getentropy(nonce,sizeof nonce)) return -1;
    for (size_t i=0; i<sizeof nonce; ++i) {
        const char *digits="0123456789abcdef";
        tmp[10+i*2]=digits[nonce[i]>>4];
        tmp[11+i*2]=digits[nonce[i]&15];
    }
    int fd=(int)bs_proj_dir_open_file(r->parent,(const uint8_t *)tmp,sizeof tmp-1,1);
    if (fd<0) return failure(fd);
    struct stat staged, named;
    int result=write_output(fd,bytes,n);
    int identified=!fstat(fd,&staged);
    if (bs_proj_fd_close(fd)) result=-1;
    // Never exchange or unlink a substituted staging name.
    if (!identified || fstatat(r->parent,tmp,&named,AT_SYMLINK_NOFOLLOW) ||
        !same_file(&staged,&named) || named.st_nlink!=1) return -12;
    if (!result && !unchanged(r)) result=-12;
    if (!result) {
#if defined(__APPLE__)
        int status=renameatx_np(r->parent,tmp,r->parent,r->leaf,RENAME_SWAP);
#else
        int status=renameat2(r->parent,tmp,r->parent,r->leaf,RENAME_EXCHANGE);
#endif
        if (status) {
            if (errno==ENOENT) result=-12;
            else if (errno==ENOSYS || errno==EINVAL || errno==EOPNOTSUPP) result=-6;
            else result=-1;
        }
    }
    if (result) {
        unlinkat(r->parent,tmp,0);
        return result;
    }
    // The old file is now at tmp. Never unlink an unexpected displaced file.
    struct stat displaced;
    if (fstatat(r->parent,tmp,&displaced,AT_SYMLINK_NOFOLLOW) ||
        !same_file(&displaced,&r->before) || unlinkat(r->parent,tmp,0)) return -13;
    return (int64_t)n;
}

int64_t bs_files_replace_finish(uint32_t id,const uint8_t *data,size_t len) {
    Replacement *r=replacement_slot(id);
    if (!id || !r) return -5;
    int64_t result=replace_output(r,data,len);
    bs_files_replace_discard(id);
    return result;
}
