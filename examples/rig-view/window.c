// Optional SDL host. The same Blood program and GPU passes serve capture and presentation.
#define _POSIX_C_SOURCE 200809L
#include "robot.h"
#include "window.h"
#include "surface.h"

int main(void) {
  load_rig();
  uint32_t id = bs_window_open(W, H);
  CHECK(id);
  SDL_Window *window = bs_window_borrow(id);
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
  RigHistory history = {0};
  bool playing = true, shadows = true, quit = false, configure = true, dirty = true;
  bool shadow_key = false, rebuild=false;
  float orbit = 0.36f, pan = 0;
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
      if (paint && tag==1) {
        if (code==SDL_SCANCODE_T) finish_flags=(finish_flags&255)|(finish_flags>=2048 ? 0 : 2816);
        if (finish_flags>=2048) {
          if (finish_flags>=32768 && code==SDL_SCANCODE_A && enabled("RIG_FULL")) finish_flags^=262144;
          if (finish_flags>=32768 && !(finish_flags&262144) && code==SDL_SCANCODE_I) finish_flags^=131072;
          if (code==SDL_SCANCODE_C)
            finish_flags=(finish_flags&32767)|(finish_flags&65536 ? 0 : finish_flags&32768 ? (finish_flags&262144)|65536 : 32768);
          if (code==SDL_SCANCODE_Y) finish_flags^=4096;
          if (code==SDL_SCANCODE_D) finish_flags^=8192;
          if (code==SDL_SCANCODE_U) finish_flags^=16384;
          if (code==SDL_SCANCODE_L) {
            unsigned preset=(finish_flags>>8)&7;
            finish_flags=(finish_flags&~1792u)|((preset==2 ? 3 : preset==3 ? 5 : 2)<<8);
          }
        } else if (code==SDL_SCANCODE_L) finish_flags=(finish_flags+256)%1536;
      }
      if (paint && tag==1 && code==SDL_SCANCODE_F) finish_flags=(finish_flags&~128u)^64;
      if (paint && tag==1 && code==SDL_SCANCODE_H) finish_flags=(finish_flags&~64u)^128;
      if (paint && tag==1 && code==SDL_SCANCODE_M) finish_flags^=2;
      if (paint && tag==1 && code==SDL_SCANCODE_G) finish_flags^=4;
      if (paint && tag==1 && code==SDL_SCANCODE_E) finish_flags^=8;
      if (paint && tag==1 && code==SDL_SCANCODE_B) finish_flags^=16;
      if (paint && tag==1 && code==SDL_SCANCODE_Q) finish_flags^=32;
      if (paint && tag==1 && code==SDL_SCANCODE_N) finish_flags^=1;
      if (paint && tag==1 && code==SDL_SCANCODE_R) rebuild=true;
      if (studio && tag == 1 && code == SDL_SCANCODE_D) light_flags ^= 1;
      if (studio && tag == 1 && code == SDL_SCANCODE_P) light_flags ^= 2;
      if (studio && tag == 1 && code == SDL_SCANCODE_T) light_flags ^= 4;
      if (tag == 1 && code == SDL_SCANCODE_1) count = 1;
      if (tag == 1 && code == SDL_SCANCODE_2) count = 10;
      if (tag == 1 && code == SDL_SCANCODE_3) count = 50;
      if (tag == 1 && code == SDL_SCANCODE_LEFT) pan = SDL_max(-12, pan-1);
      if (tag == 1 && code == SDL_SCANCODE_RIGHT) pan = SDL_min(12, pan+1);
      if (tag == 1 && code == SDL_SCANCODE_HOME) pan = 0;
      if (tag == 3 && logical > 0) {
        float u = SDL_clamp(code / (float)logical, 0.0f, 1.0f);
        if (playing) orbit = 2*u-1;
        else tick = (unsigned)(frames*u) % frames;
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
      tick = (tick+debt/1000000000ull)%frames;
      debt %= 1000000000ull;
      dirty = true;
    }
    if (!dirty && !configure) { SDL_Delay(2); continue; }
    if (rebuild) {
      if (pass.surface) wgpuSurfaceUnconfigure(surface);
      lit_close(&pass);
      wgpuInstanceAddRef(instance);
      capture_close(c);
      c=example_device(instance,surface);
      config.device=c.device;
      rebuild=false;
      configure=true;
    }
    if (configure || config.width != (uint32_t)w || config.height != (uint32_t)h) {
      config.width = w;
      config.height = h;
      wgpuSurfaceConfigure(surface, &config);
      if (!pass.surface) {
        pass = pass_open(c, config.format, w, h);
        CHECK(pass.surface);
      } else {
        CHECK(lit_resize(&pass,c.device,w,h));
      }
      configure = false;
    }
    WGPUSurfaceTexture frame = WGPU_SURFACE_TEXTURE_INIT;
    wgpuSurfaceGetCurrentTexture(surface, &frame);
    if (frame.status == WGPUSurfaceGetCurrentTextureStatus_SuccessOptimal ||
        frame.status == WGPUSurfaceGetCurrentTextureStatus_SuccessSuboptimal) {
      gfx_LitView constants;
      CHECK(prepare(&constants, tick, count, w, h, orbit, shadows, pan));
      WGPUTextureView output = wgpuTextureCreateView(frame.texture, NULL);
      WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(c.device, NULL);
      CHECK(rig_present(&history,&pass,c,enc,output,&constants,tick,count));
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
