#pragma once
#include <stddef.h>
#include <stdint.h>

// Internal SDL bridge. IDs borrow the live, single-window host on the main thread.
uint32_t bs_window_open(int32_t width, int32_t height);
void bs_window_close(uint32_t id);
uint64_t bs_window_now_ns(void);
uint32_t bs_window_title(uint32_t id, const uint8_t *bytes, size_t n);
uint32_t bs_window_capture(uint32_t id, uint32_t enabled);
uint32_t bs_window_devices(uint32_t id);
uint64_t bs_window_poll(uint32_t id, int32_t *words, size_t count);
uint32_t bs_window_metrics(uint32_t id, int32_t *words, size_t count);
uint32_t bs_window_fullscreen(uint32_t id, uint32_t enabled);
uint32_t bs_window_hide_cursor(uint32_t id, uint32_t hidden);
