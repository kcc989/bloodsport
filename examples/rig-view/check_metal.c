// Linux SDL dummy test of the Cocoa descriptor and lifetime contract.
// These doubles never create a CAMetalLayer or run a GPU.
#include <assert.h>
#include "surface.h"
#include <SDL2/SDL_metal.h>

static unsigned creates, destroys, surfaces;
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

WGPUSurface wgpuInstanceCreateSurface(WGPUInstance instance, const WGPUSurfaceDescriptor *desc) {
    const WGPUSurfaceSourceMetalLayer *src = (const void *)desc->nextInChain;
    assert(instance && src && src->chain.sType == WGPUSType_SurfaceSourceMetalLayer);
    assert(!src->chain.next && src->layer == expected);
    ++surfaces;
    return (WGPUSurface)expected;
}

int main(void) {
    WGPUInstance instance = (WGPUInstance)&creates;
    uint32_t first = bs_window_open(100, 100), second = bs_window_open(200, 100);
    assert(first && second && first != second);
    expected = bs_window_borrow(first);
    fail_create = true;
    assert(!bs_window_surface(instance, first));
    fail_create = false;
    fail_layer = true;
    assert(!bs_window_surface(instance, first));
    assert(creates == 1 && destroys == 1 && !surfaces);
    fail_layer = false;
    assert(bs_window_surface(instance, first));
    assert(bs_window_surface(instance, first));
    assert(creates == 2 && surfaces == 2);
    expected = bs_window_borrow(second);
    assert(bs_window_surface(instance, second));
    expected = bs_window_borrow(first);
    bs_window_close(first);
    bs_window_close(first);
    assert(!bs_window_surface(instance, first));
    expected = bs_window_borrow(second);
    assert(bs_window_surface(instance, second));
    bs_window_close(second);
    assert(creates == 3 && destroys == 3 && surfaces == 4);
}
