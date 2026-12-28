// Optional wgpu-native bridge. The SDL window must outlive the returned surface.
// The caller owns configuration, acquisition, presentation and release.
#pragma once
#include <SDL2/SDL.h>
#include <SDL2/SDL_syswm.h>
#include "window.h"
#include <webgpu/wgpu.h>

#if defined(SDL_VIDEO_DRIVER_COCOA)
void *bs_window_metal_layer(uint32_t id);
#endif

static inline WGPUSurface bs_window_surface(WGPUInstance instance, uint32_t id) {
    SDL_Window *window = bs_window_borrow(id);
    SDL_SysWMinfo info;
    SDL_VERSION(&info.version);
    if (!instance || !window || !SDL_GetWindowWMInfo(window, &info)) return NULL;
    WGPUSurfaceDescriptor desc = WGPU_SURFACE_DESCRIPTOR_INIT;
#if defined(SDL_VIDEO_DRIVER_COCOA)
    if (info.subsystem == SDL_SYSWM_COCOA) {
        WGPUSurfaceSourceMetalLayer src = WGPU_SURFACE_SOURCE_METAL_LAYER_INIT;
        src.layer = bs_window_metal_layer(id);
        if (!src.layer) return NULL;
        desc.nextInChain = &src.chain;
        return wgpuInstanceCreateSurface(instance, &desc);
    }
#endif
#if defined(SDL_VIDEO_DRIVER_WINDOWS)
    if (info.subsystem == SDL_SYSWM_WINDOWS) {
        WGPUSurfaceSourceWindowsHWND src = WGPU_SURFACE_SOURCE_WINDOWS_HWND_INIT;
        src.hinstance = info.info.win.hinstance;
        src.hwnd = info.info.win.window;
        if (!src.hinstance || !src.hwnd) return NULL;
        desc.nextInChain = &src.chain;
        return wgpuInstanceCreateSurface(instance, &desc);
    }
#endif
#if defined(SDL_VIDEO_DRIVER_X11)
    if (info.subsystem == SDL_SYSWM_X11) {
        WGPUSurfaceSourceXlibWindow src = WGPU_SURFACE_SOURCE_XLIB_WINDOW_INIT;
        src.display = info.info.x11.display;
        src.window = info.info.x11.window;
        desc.nextInChain = &src.chain;
        return wgpuInstanceCreateSurface(instance, &desc);
    }
#endif
#if defined(SDL_VIDEO_DRIVER_WAYLAND)
    if (info.subsystem == SDL_SYSWM_WAYLAND) {
        WGPUSurfaceSourceWaylandSurface src = WGPU_SURFACE_SOURCE_WAYLAND_SURFACE_INIT;
        src.display = info.info.wl.display;
        src.surface = info.info.wl.surface;
        desc.nextInChain = &src.chain;
        return wgpuInstanceCreateSurface(instance, &desc);
    }
#endif
    return NULL;
}
