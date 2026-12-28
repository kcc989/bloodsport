// Standalone surface smoke. Every frame clears to a slightly different blue.
#define _POSIX_C_SOURCE 200809L
#define SDL_MAIN_HANDLED
#include "surface.h"
#include "capture.h"

int main(void) {
    uint32_t id = bs_window_open(480, 300);
    CHECK(id);
    WGPUInstance instance = example_instance();
    WGPUSurface surface = bs_window_surface(instance, id);
    CHECK(surface);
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
    uint64_t start = bs_window_now_ns();
    while (!quit && shown < 120 && bs_window_now_ns() - start < 15000000000ULL) {
        int32_t words[12];
        while (bs_window_poll(id, words, 5)) {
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
            color.clearValue = (WGPUColor){0.02, 0.1, 0.15 + shown * 0.006, 1.0};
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
    return shown == 120 ? 0 : 1;
}
