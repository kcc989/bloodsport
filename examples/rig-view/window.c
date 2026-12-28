// Optional SDL host. The same Blood program and GPU passes serve capture and presentation.
#define _POSIX_C_SOURCE 200809L
#include "robot.h"
#include "window.h"
#include "surface.h"

int main(void) {
  load_robot();
  uint32_t id = bs_window_open(W, H);
  CHECK(id);
  SDL_Window *window = SDL_GetWindowFromID(id);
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
  for (size_t i=0; i<caps.formatCount; i++)
    if (caps.formats[i] == WGPUTextureFormat_BGRA8Unorm ||
        caps.formats[i] == WGPUTextureFormat_RGBA8Unorm) config.format = caps.formats[i];
  config.alphaMode = caps.alphaModes[0];
  wgpuSurfaceCapabilitiesFreeMembers(caps);

  LitPass pass = {0};
  bool playing = true, shadows = true, quit = false, configure = true, dirty = true;
  bool shadow_key = false;
  float orbit = 0.36f;
  unsigned count = 1, tick = 0;
  uint64_t previous = bs_window_now_ns(), debt = 0;
  while (!quit) {
    int w, h, logical, words[5];
    SDL_GetWindowSize(window, &logical, NULL);
    while (bs_window_poll(id, words, 5)) {
      int tag = words[0], code = words[1];
      if (tag == 7 || (tag == 1 && code == SDL_SCANCODE_ESCAPE)) quit = true;
      if (tag == 9 && code == SDL_BUTTON_LEFT) playing = !playing;
      if (tag == 4 || (tag == 2 && code == SDL_SCANCODE_S)) shadow_key = false;
      if (tag == 1 && code == SDL_SCANCODE_S && !shadow_key) {
        shadows = !shadows;
        shadow_key = true;
      }
      if (tag == 1 && code == SDL_SCANCODE_1) count = 1;
      if (tag == 1 && code == SDL_SCANCODE_2) count = 10;
      if (tag == 1 && code == SDL_SCANCODE_3) count = 50;
      if (tag == 3 && logical > 0) {
        float u = SDL_clamp(code / (float)logical, 0.0f, 1.0f);
        if (playing) orbit = 2*u-1;
        else tick = (unsigned)(120.0f*u) % 120;
      }
      dirty = true;
    }
    if (quit) break;
    SDL_GetWindowSizeInPixels(window, &w, &h);
    uint64_t now = bs_window_now_ns();
    bool visible = w > 0 && h > 0 && !(SDL_GetWindowFlags(window) & SDL_WINDOW_MINIMIZED);
    if (visible && playing) debt += (now-previous)*60;
    previous = now;
    if (!visible) { SDL_Delay(10); continue; }
    if (debt >= 1000000000ull) {
      tick = (tick+debt/1000000000ull)%120;
      debt %= 1000000000ull;
      dirty = true;
    }
    if (!dirty && !configure) { SDL_Delay(2); continue; }
    if (configure || config.width != (uint32_t)w || config.height != (uint32_t)h) {
      config.width = w;
      config.height = h;
      wgpuSurfaceConfigure(surface, &config);
      if (!pass.surface) {
        pass = lit_open(c.device, c.queue, config.format, w, h, indices, ni, 6, nv, MaxInstances, 4);
        CHECK(pass.surface);
      } else {
        wgpuTextureViewRelease(pass.depth);
        pass.depth = lit_depth(c.device, w, h, false);
        CHECK(pass.depth);
      }
      configure = false;
    }
    WGPUSurfaceTexture frame = WGPU_SURFACE_TEXTURE_INIT;
    wgpuSurfaceGetCurrentTexture(surface, &frame);
    if (frame.status == WGPUSurfaceGetCurrentTextureStatus_SuccessOptimal ||
        frame.status == WGPUSurfaceGetCurrentTextureStatus_SuccessSuboptimal) {
      size_t len = nv*count+4;
      gfx_LitView constants;
      CHECK(rig_frame(bind_rows, nv, poses, 120*nj, vertices, len, &constants, 1,
                      tick, count, w, h, orbit, shadows));
      WGPUTextureView output = wgpuTextureCreateView(frame.texture, NULL);
      WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(c.device, NULL);
      CHECK(lit_encode(&pass, c.queue, enc, output, &constants, sizeof constants,
                       vertices, sizeof(*vertices)*len));
      WGPUCommandBuffer cmd = wgpuCommandEncoderFinish(enc, NULL);
      wgpuQueueSubmit(c.queue, 1, &cmd);
      wgpuCommandBufferRelease(cmd);
      wgpuCommandEncoderRelease(enc);
      wgpuTextureViewRelease(output);
      CHECK(wgpuSurfacePresent(surface) == WGPUStatus_Success);
      char title[128];
      snprintf(title, sizeof title, "Survey crew | %s | %u rig%s | shadows %s | %dx%d",
               playing ? "Orbit" : "Scrub", count, count == 1 ? "" : "s", shadows ? "on" : "off", w, h);
      if (strcmp(title, SDL_GetWindowTitle(window))) SDL_SetWindowTitle(window, title);
      dirty = false;
    } else {
      CHECK(frame.status == WGPUSurfaceGetCurrentTextureStatus_Timeout ||
            frame.status == WGPUSurfaceGetCurrentTextureStatus_Outdated);
    }
    configure = frame.status != WGPUSurfaceGetCurrentTextureStatus_SuccessOptimal;
    if (frame.texture) wgpuTextureRelease(frame.texture);
  }
  if (pass.surface) wgpuSurfaceUnconfigure(surface);
  lit_close(&pass);
  wgpuSurfaceRelease(surface);
  capture_close(c);
  bs_window_close(id);
}
