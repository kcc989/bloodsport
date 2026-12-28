#pragma once
#include <stddef.h>
#include <stdint.h>

// Internal SDL bridge. Opaque IDs are never recycled. Borrow on the main thread.
struct SDL_Window;
struct SDL_Window *bs_window_borrow(uint32_t id);
uint32_t bs_window_create(int32_t width, int32_t height, uint32_t flags);
uint64_t bs_window_poll_any(int32_t *words, size_t count);
uint32_t bs_window_open(int32_t width, int32_t height);
void bs_window_close(uint32_t id);
uint32_t bs_window_native(uint32_t id, uint64_t *words, size_t count);
uint64_t bs_window_now_ns(void);
uint32_t bs_window_pressure(uint32_t id, uint64_t *words, size_t count);
uint32_t bs_window_title(uint32_t id, const uint8_t *bytes, size_t n);
int32_t bs_window_pointer_state(uint32_t id);
int32_t bs_window_confine(uint32_t id, uint32_t enabled);
uint32_t bs_window_capture(uint32_t id, uint32_t enabled);
uint32_t bs_window_devices(uint32_t id);
int32_t bs_window_controllers(uint32_t id, uint32_t *ids, size_t capacity);
int32_t bs_window_rumble(uint32_t id, uint32_t device, uint32_t op, uint32_t strong, uint32_t weak, uint32_t ms);
uint64_t bs_window_poll(uint32_t id, int32_t *words, size_t count);
uint32_t bs_window_metrics(uint32_t id, int32_t *words, size_t count);
int32_t bs_window_request_fullscreen(uint32_t id, uint32_t enabled);
uint32_t bs_window_fullscreen(uint32_t id, uint32_t enabled);
uint32_t bs_window_restore_cursor(uint32_t id);
uint32_t bs_window_hide_cursor(uint32_t id, uint32_t hidden);
uint32_t bs_window_text_region(uint32_t id, int32_t x, int32_t y, int32_t w, int32_t h);
uint32_t bs_window_text(uint32_t id, uint32_t enable);
uint64_t bs_window_poll_entry(int32_t *words, size_t count, uint8_t *bytes, size_t capacity);
uint32_t bs_window_discard_text(uint32_t id);
uint32_t bs_window_suspended(uint32_t id);
int32_t bs_window_monitor(uint32_t id, int32_t index, int32_t *words, size_t count);

// Main thread, live focused window and explicit clipboard effect only.
int64_t bs_window_clip_read(uint32_t id, uint8_t *dst, size_t capacity);
int64_t bs_window_clip_write(uint32_t id, const uint8_t *bytes, size_t len);

// poll_entry prefix plus absolute x,y and FIFO logical width,height (zero when absent).
uint64_t bs_window_poll_located(int32_t *words, size_t count, uint8_t *bytes, size_t capacity, uint32_t include_text);
