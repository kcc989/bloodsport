// Standalone surface smoke. Every frame clears to a slightly different blue.
#define _POSIX_C_SOURCE 200809L
#define SDL_MAIN_HANDLED
#include "surface.h"
#include "capture.h"

#if !SDL_VERSION_ATLEAST(2,26,0)
#error "Framebuffer size queries require SDL 2.26 or later"
#endif

int main(int argc, char **argv) {
    bool interactive = argc == 2 && !strcmp(argv[1], "--interactive");
    if (argc != 1 && !interactive) {
        fprintf(stderr, "Usage: present [--interactive]\n");
        return 2;
    }
    SDL_version version;
    SDL_GetVersion(&version);
    fprintf(stderr, "SDL %u.%u.%u\n", version.major, version.minor, version.patch);
    if (SDL_VERSIONNUM(version.major,version.minor,version.patch) < SDL_VERSIONNUM(2,26,0))
        return 2;
    uint32_t id = bs_window_open(480, 300);
    if (!id) {
        fprintf(stderr, "SDL window creation failed: %s\n", SDL_GetError());
        return 3;
    }
    fprintf(stderr, "Video driver %s\n", SDL_GetCurrentVideoDriver());
    WGPUInstance instance = example_instance();
    WGPUSurface surface = bs_window_surface(instance, id);
    if (!surface) {
        fprintf(stderr, "No wgpu surface for this window. SDL detail: %s\n", SDL_GetError());
        bs_window_close(id);
        wgpuInstanceRelease(instance);
        return 4;
    }
    Capture c = example_device(instance, surface);
    WGPUSurfaceCapabilities caps = WGPU_SURFACE_CAPABILITIES_INIT;
    CHECK(wgpuSurfaceGetCapabilities(surface, c.adapter, &caps) == WGPUStatus_Success);
    CHECK(caps.formatCount && caps.alphaModeCount);
    WGPUSurfaceConfiguration config = WGPU_SURFACE_CONFIGURATION_INIT;
    config.device = c.device;
    config.format = caps.formats[0];
    config.alphaMode = caps.alphaModes[0];
    wgpuSurfaceCapabilitiesFreeMembers(caps);
    unsigned shown = 0;
    bool configured = false, quit = false;
    bool down = false, released = false, resized = false, confirmed = false;
    int32_t initial[12] = {0};
    if (interactive) {
        CHECK(bs_window_metrics(id, initial, 12));
        CHECK(initial[5] && initial[6] && initial[7] && initial[8]);
        const char prompt[] = "Resize and tap Space";
        CHECK(bs_window_title(id, (const uint8_t *)prompt, sizeof prompt - 1));
        fprintf(stderr, "Resize this window and tap Space within 30 seconds. Escape aborts.\n");
    }
    uint64_t budget = interactive ? 30000000000ULL : 15000000000ULL;
    uint64_t start = bs_window_now_ns();
    while (!quit && (shown < 120 || (interactive && !confirmed)) && bs_window_now_ns() - start < budget) {
        int32_t words[12];
        while (bs_window_poll(id, words, 5)) {
            if (words[0] == 1 && words[1] == SDL_SCANCODE_SPACE) down = true;
            if (words[0] == 2 && words[1] == SDL_SCANCODE_SPACE && down) released = true;
            if (words[0] == 4) down = false;
            if (words[0] == 6 && words[1] > 0 && words[2] > 0 &&
                (words[1] != initial[5] || words[2] != initial[6])) resized = true;
            if (words[0] == 7 || (words[0] == 1 && words[1] == SDL_SCANCODE_ESCAPE))
                quit = true;
        }
        if (quit) break;
        CHECK(bs_window_metrics(id, words, 12));
        if (!words[7] || !words[8]) {
            SDL_Delay(10);
            continue;
        }
        if (config.width != (uint32_t)words[7] || config.height != (uint32_t)words[8]) {
            config.width = words[7];
            config.height = words[8];
            wgpuSurfaceConfigure(surface, &config);
            configured = true;
        }
        WGPUSurfaceTexture frame = WGPU_SURFACE_TEXTURE_INIT;
        wgpuSurfaceGetCurrentTexture(surface, &frame);
        if (frame.status == WGPUSurfaceGetCurrentTextureStatus_SuccessOptimal ||
            frame.status == WGPUSurfaceGetCurrentTextureStatus_SuccessSuboptimal) {
            CHECK(frame.texture);
            WGPURenderPassColorAttachment color = WGPU_RENDER_PASS_COLOR_ATTACHMENT_INIT;
            color.view = wgpuTextureCreateView(frame.texture, NULL);
            CHECK(color.view);
            color.loadOp = WGPULoadOp_Clear;
            color.storeOp = WGPUStoreOp_Store;
            color.clearValue = (WGPUColor){0.02, 0.1, 0.15 + (shown % 120) * 0.006, 1.0};
            WGPURenderPassDescriptor desc = WGPU_RENDER_PASS_DESCRIPTOR_INIT;
            desc.colorAttachmentCount = 1;
            desc.colorAttachments = &color;
            WGPUCommandEncoder encoder = wgpuDeviceCreateCommandEncoder(c.device, NULL);
            CHECK(encoder);
            WGPURenderPassEncoder pass = wgpuCommandEncoderBeginRenderPass(encoder, &desc);
            CHECK(pass);
            wgpuRenderPassEncoderEnd(pass);
            wgpuRenderPassEncoderRelease(pass);
            WGPUCommandBuffer cmd = wgpuCommandEncoderFinish(encoder, NULL);
            CHECK(cmd);
            wgpuQueueSubmit(c.queue, 1, &cmd);
            wgpuCommandBufferRelease(cmd);
            wgpuCommandEncoderRelease(encoder);
            wgpuTextureViewRelease(color.view);
            CHECK(wgpuSurfacePresent(surface) == WGPUStatus_Success);
            ++shown;
            if (interactive && !confirmed && resized && released &&
                (words[5] != initial[5] || words[6] != initial[6]) &&
                (words[7] != initial[7] || words[8] != initial[8])) {
                fprintf(stderr, "Presented after resize: logical %dx%d, pixels %dx%d\n",
                        words[5], words[6], words[7], words[8]);
                confirmed = true;
            }
        } else {
            CHECK(frame.status == WGPUSurfaceGetCurrentTextureStatus_Timeout ||
                  frame.status == WGPUSurfaceGetCurrentTextureStatus_Outdated);
        }
        if (frame.status == WGPUSurfaceGetCurrentTextureStatus_Outdated ||
            frame.status == WGPUSurfaceGetCurrentTextureStatus_SuccessSuboptimal)
            config.width = 0;
        if (frame.texture) wgpuTextureRelease(frame.texture);
        SDL_Delay(10);
    }
    if (configured) wgpuSurfaceUnconfigure(surface);
    wgpuSurfaceRelease(surface);
    capture_close(c);
    bs_window_close(id);
    printf("Presented %u frames\n", shown);
    CHECK(!bs_window_borrow(id));
    if (interactive)
        fprintf(stderr, "Space pair %d, resize event %d, resized frame after input %d\n",
                released, resized, confirmed);
    if (shown < 120 || (interactive && !confirmed)) {
        fprintf(stderr, "Incomplete presentation (%s)\n", quit ? "closed early" : "deadline");
        return 5;
    }
    return 0;
}
