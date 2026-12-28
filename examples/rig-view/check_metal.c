// Linux SDL dummy test of the Cocoa view and its lifetime.
// These doubles never create a CAMetalLayer or run a GPU.
#include <assert.h>
#include <stdbool.h>
#include <SDL2/SDL.h>
#include <SDL2/SDL_syswm.h>
#include <SDL2/SDL_metal.h>
#include "window.h"

static unsigned creates, destroys;
static bool fail_create, fail_layer;
static SDL_Window *expected;

SDL_bool SDL_GetWindowWMInfo(SDL_Window *window, SDL_SysWMinfo *info) {
    assert(window == expected);
    info->subsystem = SDL_SYSWM_COCOA;
    return SDL_TRUE;
}

SDL_MetalView SDL_Metal_CreateView(SDL_Window *window) {
    if (fail_create) return NULL;
    ++creates;
    return window;
}

void *SDL_Metal_GetLayer(SDL_MetalView view) {
    return fail_layer ? NULL : view;
}

void SDL_Metal_DestroyView(SDL_MetalView view) {
    assert(view == expected && SDL_GetWindowID(view));
    ++destroys;
}

static bool has_view(uint32_t id) {
    uint64_t words[3];
    uint32_t kind = bs_window_native(id, words, 3);
    assert(!kind || (kind == 1 && words[1] == (uintptr_t)expected));
    return kind;
}

int main(void) {
    uint32_t first = bs_window_open(100, 100), second = bs_window_open(200, 100);
    assert(first && second && first != second);
    expected = bs_window_borrow(first);
    fail_create = true;
    assert(!has_view(first));
    fail_create = false;
    fail_layer = true;
    assert(!has_view(first));
    assert(creates == 1 && destroys == 1);
    fail_layer = false;
    assert(has_view(first));
    assert(has_view(first));
    assert(creates == 2);
    expected = bs_window_borrow(second);
    assert(has_view(second));
    expected = bs_window_borrow(first);
    bs_window_close(first);
    bs_window_close(first);
    assert(!has_view(first));
    expected = bs_window_borrow(second);
    assert(has_view(second));
    bs_window_close(second);
    assert(creates == 3 && destroys == 3);
}
