#pragma once
#include <stdint.h>
#include <stddef.h>

// Synchronous, main-thread-only. A root token is never an OS descriptor.
int64_t bs_files_root(const uint8_t *path, size_t len);
int64_t bs_files_read(uint32_t id, const uint8_t *name, size_t len, uint8_t *out, size_t capacity);
int32_t bs_files_close(uint32_t id);
