// Linux host for scene.blood. No texture readback or device-wide waits per frame.
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "scene.h"
#include "window.h"
#include "surface.h"
#include "triangle.h"
#include "compute_instance.h"

static void adapter_ready(WGPURequestAdapterStatus status, WGPUAdapter adapter,
                          WGPUStringView message, void *out, void *unused) {
    (void)unused;
    if (status == WGPURequestAdapterStatus_Success) *(WGPUAdapter *)out = adapter;
    else fprintf(stderr, "%.*s\n", (int)message.length, message.data);
}

static void device_ready(WGPURequestDeviceStatus status, WGPUDevice device,
                         WGPUStringView message, void *out, void *unused) {
    (void)unused;
    if (status == WGPURequestDeviceStatus_Success) *(WGPUDevice *)out = device;
    else fprintf(stderr, "%.*s\n", (int)message.length, message.data);
}

typedef struct {
    WGPUInstance instance;
    WGPUSurface surface;
    WGPUAdapter adapter;
    WGPUDevice device;
    WGPUQueue queue;
    WGPUSurfaceConfiguration config;
    TrianglePass pass;
    bool configured;
} DisplayHost;

static bool setup(DisplayHost *host, uint32_t id) {
    WGPUInstanceDescriptor desc;
    WGPUInstanceExtras extras;
    bs_configure_compute_instance(&desc, &extras, getenv("BS_ALLOW_NONCOMPLIANT"));
    host->instance = wgpuCreateInstance(&desc);
    host->surface = bs_window_surface(host->instance, id);
    if (!host->surface) { fprintf(stderr, "No surface, SDL %s: %s\n", SDL_GetCurrentVideoDriver(), SDL_GetError()); return false; }
    WGPURequestAdapterOptions options = WGPU_REQUEST_ADAPTER_OPTIONS_INIT;
    options.compatibleSurface = host->surface;
    // wgpu-native 29 resolves requests synchronously, as in examples/draw.
    wgpuInstanceRequestAdapter(host->instance, &options, (WGPURequestAdapterCallbackInfo){
        .mode = WGPUCallbackMode_AllowSpontaneous, .callback = adapter_ready,
        .userdata1 = &host->adapter});
    if (!host->adapter) { fprintf(stderr,"No adapter\n"); return false; }
    WGPUAdapterInfo info = WGPU_ADAPTER_INFO_INIT;
    if (wgpuAdapterGetInfo(host->adapter, &info) == WGPUStatus_Success) {
        printf("Adapter %.*s%s\n", (int)info.device.length, info.device.data,
               info.adapterType == WGPUAdapterType_CPU ? " (CPU)" : "");
        wgpuAdapterInfoFreeMembers(info);
    }
    wgpuAdapterRequestDevice(host->adapter, NULL, (WGPURequestDeviceCallbackInfo){
        .mode = WGPUCallbackMode_AllowSpontaneous, .callback = device_ready,
        .userdata1 = &host->device});
    if (!host->device) return false;
    host->queue = wgpuDeviceGetQueue(host->device);
    if (!host->queue) return false;
    WGPUSurfaceCapabilities caps = WGPU_SURFACE_CAPABILITIES_INIT;
    if (wgpuSurfaceGetCapabilities(host->surface, host->adapter, &caps) != WGPUStatus_Success)
        return false;
    host->config = (WGPUSurfaceConfiguration)WGPU_SURFACE_CONFIGURATION_INIT;
    host->config.device = host->device;
    if (caps.formatCount) host->config.format = caps.formats[0];
    if (caps.alphaModeCount) host->config.alphaMode = caps.alphaModes[0];
    wgpuSurfaceCapabilitiesFreeMembers(caps);
    if (host->config.format == WGPUTextureFormat_Undefined) return false;
    host->pass = triangle_open(host->device, host->config.format);
    return host->pass.group != NULL;
}

static void release(DisplayHost *host) {
    triangle_close(&host->pass);
    if (host->configured) wgpuSurfaceUnconfigure(host->surface);
    if (host->surface) wgpuSurfaceRelease(host->surface);
    if (host->queue) wgpuQueueRelease(host->queue);
    if (host->device) wgpuDeviceRelease(host->device);
    if (host->adapter) wgpuAdapterRelease(host->adapter);
    if (host->instance) wgpuInstanceRelease(host->instance);
}

static bool draw(DisplayHost *host, uint32_t w, uint32_t h, const gfx_Triangle *record) {
    if (w != host->config.width || h != host->config.height || !host->configured) {
        host->config.width = w;
        host->config.height = h;
        wgpuSurfaceConfigure(host->surface, &host->config);
        host->configured = true;
    }
    WGPUSurfaceTexture frame = WGPU_SURFACE_TEXTURE_INIT;
    wgpuSurfaceGetCurrentTexture(host->surface, &frame);
    bool ok = false;
    if (frame.status == WGPUSurfaceGetCurrentTextureStatus_SuccessOptimal ||
        frame.status == WGPUSurfaceGetCurrentTextureStatus_SuccessSuboptimal) {
        WGPUTextureView view = wgpuTextureCreateView(frame.texture, NULL);
        WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(host->device, NULL);
        if (enc && triangle_encode(&host->pass, host->queue, enc, view, w, h, record, sizeof *record)) {
            WGPUCommandBuffer commands = wgpuCommandEncoderFinish(enc, NULL);
            if (commands) {
                wgpuQueueSubmit(host->queue, 1, &commands);
                wgpuCommandBufferRelease(commands);
                ok = wgpuSurfacePresent(host->surface) == WGPUStatus_Success;
            }
        }
        if (enc) wgpuCommandEncoderRelease(enc);
        if (view) wgpuTextureViewRelease(view);
    } else if (frame.status == WGPUSurfaceGetCurrentTextureStatus_Timeout ||
               frame.status == WGPUSurfaceGetCurrentTextureStatus_Outdated) {
        ok = true;
    }
    if (frame.texture) wgpuTextureRelease(frame.texture);
    if (frame.status != WGPUSurfaceGetCurrentTextureStatus_SuccessOptimal)
        host->config.width = 0;
    return ok;
}

static bool run(DisplayHost *host, uint32_t id, uint32_t ids[2]) {
    SDL_Window *window = SDL_GetWindowFromID(id);
    bool active = (SDL_GetWindowFlags(window) & SDL_WINDOW_INPUT_FOCUS) != 0;
    bool dirty = true;
    uint32_t held = 0;
    uint64_t debt = 0, previous = bs_window_now_ns(), ticks = 0;
    for (;;) {
        int32_t words[5];
        uint64_t stamp;
        bool jump = false;
        while ((stamp = bs_window_poll(id, words, 5))) {
            int tag = words[0], code = words[1];
            if (tag == 7 || (tag == 1 && code == SDL_SCANCODE_ESCAPE)) return true;
            if (tag == 4 || tag == 5) {
                active = tag == 5;
                dirty = true;
                debt = 0;
                previous = bs_window_now_ns();
                jump = false;
            }
            if (tag == 6) dirty = true;
            if (tag == 1 || tag == 2 || tag == 4) {
                uint32_t bits = launch_key(held, tag, code, stamp - 1);
                held = bits & 1;
                jump |= bits >> 1;
            }
            if ((tag == 9 && code == 1) || tag == 11 || (tag == 15 && code == 0)) jump = true;
        }
        int width, height;
        SDL_GetWindowSizeInPixels(window, &width, &height);
        bool visible = width > 0 && height > 0 && !(SDL_GetWindowFlags(window) & SDL_WINDOW_MINIMIZED);
        uint64_t now = bs_window_now_ns();
        debt = active && visible ? debt + (now - previous) * 60 : 0;
        previous = now;
        if (!visible || (!active && !dirty && host->config.width)) { SDL_Delay(8); continue; }
        unsigned steps = (unsigned)SDL_min(debt / 1000000000ULL, 8ULL);
        debt %= 1000000000ULL;
        gfx_Triangle record;
        if (launch_frame(ids, 2, &record, 1, width, height, steps, active && jump) != 1 ||
            blood_last_trap_code() || !draw(host, width, height, &record)) return false;
        ticks += steps;
        if (dirty) {
            char title[96];
            snprintf(title, sizeof title, "Launch | %s | %dx%d", active ? "Space to jump" : "Paused", width, height);
            SDL_SetWindowTitle(window, title);
            printf("%s | tick %llu\n", title, (unsigned long long)ticks);
            dirty = false;
        }
        SDL_Delay(1);
    }
}

int main(void) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    if (launch_version() != 65536) return 1;
    uint32_t id = bs_window_open(640, 400);
    if (!id) { fprintf(stderr, "%s\n", SDL_GetError()); return 1; }
    DisplayHost host = {0};
    uint32_t ids[2] = {0};
    bool ok = setup(&host, id) && launch_open(ids, 2) == 1 && run(&host, id, ids);
    if (ids[0] && launch_close(ids, 2) != 1) ok = false;
    release(&host);
    bs_window_close(id);
    if (ok) puts("Stopped");
    else fprintf(stderr, "Launch failed on native GPU or scene boundary\n");
    return ok ? 0 : 1;
}
