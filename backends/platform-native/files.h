#pragma once
#include <stdint.h>
#include <stddef.h>

// POSIX reads return -12 on detected size or modification-time changes.
// Main-thread-only. A root token is never an OS descriptor.
int64_t bs_files_root(const uint8_t *path, size_t len);
int64_t bs_files_read(uint32_t id, const uint8_t *name, size_t len, uint8_t *out, size_t capacity);
int32_t bs_files_close(uint32_t id);

// Main-thread control. Worker copies the key and owns its directory reference.
// Positive token from begin must be released exactly once, even after cancel.
int64_t bs_files_begin(uint32_t id, const uint8_t *name, size_t len, uint64_t limit);
// Start at an absolute offset. Limit applies to the whole file. Past EOF returns -14.
int64_t bs_files_begin_at(uint32_t id, const uint8_t *name, size_t len, uint64_t limit, uint64_t start);
int64_t bs_files_poll(uint32_t token, uint8_t *out, size_t capacity);
int32_t bs_files_cancel(uint32_t token);
int32_t bs_files_release(uint32_t token);

// Explicit create-only selection, independent of read roots. One main-thread
// finish or discard per positive selection. Negative outcomes never replace.
int32_t bs_files_save_available(void);
int64_t bs_files_save_choose(const uint8_t *path, size_t len);
int64_t bs_files_save_finish(uint32_t id, const uint8_t *data, size_t len);
int32_t bs_files_save_discard(uint32_t id);

// Independent replacement authority. Read the selected current bytes once,
// then finish or discard. Finish consumes even on error. -12 = changed,
// -13 = committed but cleanup needs attention. Main-thread only.
int32_t bs_files_replace_available(void);
int64_t bs_files_replace_choose(const uint8_t *path,size_t len);
int64_t bs_files_replace_read(uint32_t id,uint8_t *dst,size_t cap);
int64_t bs_files_replace_finish(uint32_t id,const uint8_t *data,size_t len);
int32_t bs_files_replace_discard(uint32_t id);
