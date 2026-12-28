#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"
#include "graph_shaders.h"
#include "surface.h"

// A fixed-size presentation surface for the same graph as the capture test.
int main(void) {
  uint32_t id=bs_window_create(512,320,0);
  CHECK(id);
  WGPUInstance instance=example_instance();
  WGPUSurface surface=bs_window_surface(instance,id);
  CHECK(surface);
  Capture c=example_device(instance,surface);
  graph_limits(c);
  WGPUSurfaceCapabilities caps=WGPU_SURFACE_CAPABILITIES_INIT;
  CHECK(wgpuSurfaceGetCapabilities(surface,c.adapter,&caps)==WGPUStatus_Success && caps.alphaModeCount);
  WGPUSurfaceConfiguration config=WGPU_SURFACE_CONFIGURATION_INIT;
  config.device=c.device;
  config.width=512;
  config.height=320;
  config.alphaMode=caps.alphaModes[0];
  for (size_t i=0;i<caps.formatCount;i++)
    if (caps.formats[i]==WGPUTextureFormat_BGRA8Unorm || caps.formats[i]==WGPUTextureFormat_RGBA8Unorm)
      config.format=caps.formats[i];
  CHECK(config.format!=WGPUTextureFormat_Undefined);
  wgpuSurfaceCapabilitiesFreeMembers(caps);
  wgpuSurfaceConfigure(surface,&config);
  GfxCommands ctx={.device=c.device,.queue=c.queue,.format=config.format,
                   .stream=tile_validate,.width=512,.height=320};
  gfx_Command ops[24];
  uint32_t data[278]={0};
  unsigned n=graph_plan(ops,24,data,278,0,0,0);
  CHECK(gfx_issue(&ctx,ops,n,data,sizeof data,code,4,NULL) && ctx.live==17);
  bool dirty=true,quit=false,load=true,swap=false;
  while (!quit) {
    int32_t event[5];
    while (bs_window_poll(id,event,5)) {
      if (event[0]==7 || (event[0]==1 && event[1]==SDL_SCANCODE_ESCAPE)) quit=true;
      if (event[0]==1 && event[1]==SDL_SCANCODE_D) load=!load;
      if (event[0]==1 && event[1]==SDL_SCANCODE_S) swap=!swap;
      dirty=true;
    }
    if (!dirty || quit || bs_window_suspended(id)) { SDL_Delay(10); continue; }
    WGPUSurfaceTexture frame=WGPU_SURFACE_TEXTURE_INIT;
    wgpuSurfaceGetCurrentTexture(surface,&frame);
    if (frame.status==WGPUSurfaceGetCurrentTextureStatus_SuccessOptimal ||
        frame.status==WGPUSurfaceGetCurrentTextureStatus_SuccessSuboptimal) {
      WGPUTextureView view=wgpuTextureCreateView(frame.texture,NULL);
      n=graph_plan(ops,24,data,278,1,load,swap);
      CHECK(view && gfx_issue(&ctx,ops,n,NULL,0,code,4,view));
      wgpuTextureViewRelease(view);
      CHECK(wgpuSurfacePresent(surface)==WGPUStatus_Success);
      char title[96];
      snprintf(title,sizeof title,"Print layers | D: %s | S: %s",load?"loaded":"cleared",swap?"mint":"coral");
      SDL_SetWindowTitle(bs_window_borrow(id),title);
      dirty=false;
    } else {
      CHECK(frame.status==WGPUSurfaceGetCurrentTextureStatus_Timeout ||
            frame.status==WGPUSurfaceGetCurrentTextureStatus_Outdated);
    }
    if (frame.texture) wgpuTextureRelease(frame.texture);
    if (frame.status==WGPUSurfaceGetCurrentTextureStatus_Outdated) wgpuSurfaceConfigure(surface,&config);
  }
  n=graph_plan(ops,24,data,278,2,0,0);
  CHECK(gfx_issue(&ctx,ops,n,NULL,0,code,4,NULL) && !ctx.live);
  gfx_commands_close(&ctx);
  wgpuSurfaceUnconfigure(surface);
  wgpuSurfaceRelease(surface);
  capture_close(c);
  bs_window_close(id);
}
