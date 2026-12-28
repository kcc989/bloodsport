// Optional SDL host. The same Blood program and GPU passes serve capture and presentation.
#define _POSIX_C_SOURCE 200809L
#include "scene.h"
#include "window.h"
#include "surface.h"

typedef struct { float progress,orbit; bool debug,playing; unsigned generation; } State;

static bool run(uint32_t id, State *state) {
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

  Scene scene={0};
  scene_open(&scene,c,config.format);
  bool restart=false, dirty=true, configure=true, configured=false, quit=false;
  uint64_t last=bs_window_now_ns();
  while (!quit && !restart) {
    int w,h,logical,words[5];
    SDL_GetWindowSize(window,&logical,NULL);
    while (bs_window_poll(id,words,5)) {
      int tag=words[0], code=words[1];
      if (tag==7 || (tag==1 && code==SDL_SCANCODE_ESCAPE)) quit=true;
      if (tag==1 && code==SDL_SCANCODE_R) restart=true;
      if (tag==1 && code==SDL_SCANCODE_SPACE) state->playing=!state->playing;
      if (tag==1 && code==SDL_SCANCODE_UP) state->orbit=SDL_min(1,state->orbit+0.25f);
      if (tag==1 && code==SDL_SCANCODE_DOWN) state->orbit=SDL_max(-1,state->orbit-0.25f);
      if (tag==9 && code==SDL_BUTTON_LEFT) state->debug=!state->debug;
      if (tag==3 && logical>0) {
        state->progress=code/(float)logical;
        state->playing=false;
      }
      dirty=true;
    }
    if (quit || restart) break;
    uint64_t now=bs_window_now_ns();
    if (state->playing) {
      state->progress+=SDL_min(now-last,100000000ull)/6000000000.0f;
      if (state->progress>=1) state->progress-=1;
      dirty=true;
    }
    last=now;
    SDL_GetWindowSizeInPixels(window,&w,&h);
    if ((!dirty && !configure) || !w || !h || SDL_GetWindowFlags(window)&SDL_WINDOW_MINIMIZED) {
      SDL_Delay(8);
      continue;
    }
    if (configure || config.width!=(uint32_t)w || config.height!=(uint32_t)h) {
      config.width=w;
      config.height=h;
      wgpuSurfaceConfigure(surface,&config);
      configured=true;
    }
    WGPUSurfaceTexture frame = WGPU_SURFACE_TEXTURE_INIT;
    wgpuSurfaceGetCurrentTexture(surface, &frame);
    if (frame.status == WGPUSurfaceGetCurrentTextureStatus_SuccessOptimal ||
        frame.status == WGPUSurfaceGetCurrentTextureStatus_SuccessSuboptimal) {
      WGPUTextureView output=wgpuTextureCreateView(frame.texture,NULL);
      WGPUCommandEncoder enc=scene_frame(&scene,output,w,h,state->progress,state->orbit,state->debug);
      WGPUCommandBuffer cmd = wgpuCommandEncoderFinish(enc, NULL);
      wgpuQueueSubmit(c.queue, 1, &cmd);
      wgpuCommandBufferRelease(cmd);
      wgpuCommandEncoderRelease(enc);
      wgpuTextureViewRelease(output);
      CHECK(wgpuSurfacePresent(surface) == WGPUStatus_Success);
      char title[128];
      snprintf(title,sizeof title,"Route | %u | %s | %dx%d",state->generation,
               state->debug ? "path" : "hidden",w,h);
      if (strcmp(title, SDL_GetWindowTitle(window))) SDL_SetWindowTitle(window, title);
      dirty = false;
    } else if (frame.status==WGPUSurfaceGetCurrentTextureStatus_Lost) {
      restart=true;
    } else {
      CHECK(frame.status == WGPUSurfaceGetCurrentTextureStatus_Timeout ||
            frame.status == WGPUSurfaceGetCurrentTextureStatus_Outdated);
    }
    configure = frame.status != WGPUSurfaceGetCurrentTextureStatus_SuccessOptimal;
    if (frame.texture) wgpuTextureRelease(frame.texture);
  }
  if (configured) wgpuSurfaceUnconfigure(surface);
  scene_close(&scene);
  wgpuSurfaceRelease(surface);
  capture_close(c);
  return restart && !quit;
}

int main(void) {
  uint32_t id=bs_window_open(960,640);
  CHECK(id);
  State state={.progress=0.25f,.debug=true,.generation=1};
  while (run(id,&state)) state.generation++;
  bs_window_close(id);
}
