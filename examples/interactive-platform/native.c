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

typedef enum { PRESENTED, RETRY, LOST, FAILED } DrawResult;

static DrawResult draw(DisplayHost *host, uint32_t w, uint32_t h, const gfx_Triangle *record) {
    if (w != host->config.width || h != host->config.height || !host->configured) {
        host->config.width = w;
        host->config.height = h;
        wgpuSurfaceConfigure(host->surface, &host->config);
        host->configured = true;
    }
    WGPUSurfaceTexture frame = WGPU_SURFACE_TEXTURE_INIT;
    wgpuSurfaceGetCurrentTexture(host->surface, &frame);
    DrawResult result = FAILED;
    if (frame.status == WGPUSurfaceGetCurrentTextureStatus_SuccessOptimal ||
        frame.status == WGPUSurfaceGetCurrentTextureStatus_SuccessSuboptimal) {
        if (!frame.texture) return FAILED;
        WGPUTextureView view = wgpuTextureCreateView(frame.texture, NULL);
        WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(host->device, NULL);
        if (view && enc && triangle_encode(&host->pass, host->queue, enc, view, w, h, record, sizeof *record)) {
            WGPUCommandBuffer commands = wgpuCommandEncoderFinish(enc, NULL);
            if (commands) {
                wgpuQueueSubmit(host->queue, 1, &commands);
                wgpuCommandBufferRelease(commands);
                if (wgpuSurfacePresent(host->surface) == WGPUStatus_Success) result = PRESENTED;
                else fprintf(stderr, "Surface presentation failed\n");
            }
        }
        if (enc) wgpuCommandEncoderRelease(enc);
        if (view) wgpuTextureViewRelease(view);
    } else if (frame.status == WGPUSurfaceGetCurrentTextureStatus_Timeout ||
               frame.status == WGPUSurfaceGetCurrentTextureStatus_Outdated) {
        result = RETRY;
    } else if (frame.status == WGPUSurfaceGetCurrentTextureStatus_Lost) {
        result = LOST;
    } else {
        fprintf(stderr, "Surface acquisition failed (%d)\n", (int)frame.status);
    }
    if (frame.texture) wgpuTextureRelease(frame.texture);
    if (frame.status == WGPUSurfaceGetCurrentTextureStatus_SuccessSuboptimal ||
        frame.status == WGPUSurfaceGetCurrentTextureStatus_Outdated)
        host->config.width = 0;
    return result;
}

typedef struct {
    DisplayHost host;
    uint32_t id, ids[2], held;
    uint64_t debt, previous, ticks;
    bool active, dirty, jump, recreate;
    const char *name;
} Scene;

static bool open_scene(Scene *s, const char *name, int width, int height, int left) {
    s->id = bs_window_open(width, height);
    if (!s->id) { fprintf(stderr, "%s\n", SDL_GetError()); return false; }
    SDL_Window *window = bs_window_borrow(s->id);
    if (left >= 0) SDL_SetWindowPosition(window, left, 100);
    s->name = name;
    s->active = (SDL_GetWindowFlags(window) & SDL_WINDOW_INPUT_FOCUS) != 0;
    s->dirty = true;
    s->previous = bs_window_now_ns();
    return setup(&s->host, s->id) && launch_open(s->ids, 2) == 1;
}

static bool close_scene(Scene *s) {
    if (!s->id) return true;
    bool ok = !s->ids[0] || launch_close(s->ids, 2) == 1;
    release(&s->host);
    bs_window_close(s->id);
    *s = (Scene){0};
    return ok;
}

static bool dispatch(Scene *s, int tag, int code, uint64_t stamp) {
    if (tag == 7 || (tag == 1 && code == SDL_SCANCODE_ESCAPE)) return close_scene(s);
    if (tag == 4 || tag == 5) {
        s->active = tag == 5;
        s->dirty = true;
        s->debt = 0;
        s->previous = bs_window_now_ns();
        s->jump = false;
    }
    if (tag == 6) s->dirty = true;
    if (tag == 1 && code == SDL_SCANCODE_R) s->recreate = s->dirty = true;
    if (tag == 1 || tag == 2 || tag == 4) {
        uint32_t bits = launch_key(s->held, tag, code, stamp);
        s->held = bits & 1;
        s->jump |= bits >> 1;
    }
    if ((tag == 9 && code == 1) || tag == 11 || (tag == 15 && code == 0)) s->jump = true;
    return true;
}

// Only rebuild the renderer. The caller keeps the world, input and clock.
static bool rebuild(Scene *s) {
    release(&s->host);
    s->host = (DisplayHost){0};
    if (!setup(&s->host, s->id)) return false;
    printf("%s | rebuilt renderer at tick %llu\n", s->name, (unsigned long long)s->ticks);
    s->previous = bs_window_now_ns();
    return true;
}

static bool update(Scene *s) {
    int32_t metrics[12];
    if (!bs_window_metrics(s->id, metrics, 12)) return false;
    int width = metrics[7], height = metrics[8];
    bool visible = width > 0 && height > 0;
    uint64_t now = bs_window_now_ns();
    s->debt = s->active && visible ? s->debt + (now - s->previous) * 60 : 0;
    s->previous = now;
    bool jump = s->active && s->jump;
    s->jump = false;
    if (!visible || (!s->active && !s->dirty && s->host.config.width)) return true;
    if (s->recreate) {
        s->recreate = false;
        if (!rebuild(s)) return false;
    }
    unsigned steps = (unsigned)SDL_min(s->debt / 1000000000ULL, 8ULL);
    s->debt %= 1000000000ULL;
    gfx_Triangle record;
    if (launch_frame(s->ids, 2, &record, 1, width, height, steps, jump) != 1 ||
        blood_last_trap_code()) return false;
    s->ticks += steps;
    DrawResult result = draw(&s->host, width, height, &record);
    if (result == LOST && rebuild(s)) result = draw(&s->host, width, height, &record);
    if (result == RETRY) {
        s->dirty = true;
        return true;
    }
    if (result != PRESENTED) return false;
    if (s->dirty) {
        char title[96];
        snprintf(title, sizeof title, "%s | %s | %dx%d", s->name,
                 s->active ? "Space to jump" : "Paused", width, height);
        SDL_SetWindowTitle(bs_window_borrow(s->id), title);
        printf("%s | tick %llu\n", title, (unsigned long long)s->ticks);
        s->dirty = false;
    }
    return true;
}

int main(int argc, char **argv) {
    setvbuf(stdout, NULL, _IOLBF, 0);
    bool pair = argc == 2 && !strcmp(argv[1], "--pair");
    if (launch_version() != 65536 || (argc > 1 && !pair)) return 1;
    Scene a = {0}, b = {0};
    bool ok = pair ? open_scene(&a, "Left", 400, 300, 50) &&
                     open_scene(&b, "Right", 400, 300, 540)
                   : open_scene(&a, "Launch", 640, 400, -1);
    while (ok && (a.id || b.id)) {
        int32_t words[6];
        uint64_t stamp;
        while (ok && (stamp = bs_window_poll_any(words, 6))) {
            Scene *s = (uint32_t)words[5] == a.id ? &a : &b;
            ok = s->id == (uint32_t)words[5] && dispatch(s, words[0], words[1], stamp - 1);
        }
        if (ok && a.id) ok = update(&a);
        if (ok && b.id) ok = update(&b);
        SDL_Delay(a.active || b.active ? 1 : 8);
    }
    if (!close_scene(&a)) ok = false;
    if (!close_scene(&b)) ok = false;
    if (ok) puts("Stopped");
    else fprintf(stderr, "Launch failed on native GPU or scene boundary\n");
    return ok ? 0 : 1;
}
