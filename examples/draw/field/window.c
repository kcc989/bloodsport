#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"
#include "graph_shaders.h"
#include "canopy_shaders.h"
#include "aperture_shaders.h"
#include "silk_shaders.h"
#include "surface.h"

// A fixed-size presentation surface for the same graph as the capture test.
int main(int argc,char **argv) {
  bool canopy=argc==2 && !strcmp(argv[1],"--canopy");
  bool dust=argc==2 && !strcmp(argv[1],"--aperture");
  bool silk=argc==2 && !strcmp(argv[1],"--silk");
  unsigned ms=1100,flags=15;
  bool playing=false;
  unsigned x=256,y=silk?280:160,tick=0,radius=124,candidates=2560;
  unsigned mode=0,sun=16,split=0;
  const WGPUStringView *shaders=silk?silk_code:dust?dust_code:canopy?canopy_code:code;
  unsigned count=canopy?3:4;
  uint32_t id=bs_window_create(512,320,0);
  CHECK(id);
  WGPUInstance instance=example_instance();
  WGPUSurface surface=bs_window_surface(instance,id);
  CHECK(surface);
  Capture c=example_device(instance,surface);
  if (silk) silk_limits(c); else if (dust) dust_limits(c); else if (canopy) canopy_limits(c); else graph_limits(c);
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
  gfx_Command ops[40];
  uint32_t data[2624]={0};
  if (dust) CHECK(dust_seed(data,2624,73));
  if (canopy) CHECK(canopy_mesh(data,160,0));
  unsigned n=silk?silk_plan(ops,32,data,2064,0,ms,x,y,flags):dust?dust_plan(ops,24,data,2624,0,0,0,0,0,0,0):
    canopy?canopy_plan(ops,40,data,160,0,0,0,0,0):graph_plan(ops,24,data,278,0,0,0);
  CHECK(gfx_issue(&ctx,ops,n,data,sizeof data,shaders,count,NULL) && ctx.live==(silk?22:(canopy || dust)?16:17));
  bool update_map=true,dirty=true,quit=false,load=true,swap=false;
  Uint32 last=SDL_GetTicks();
  while (!quit) {
    int32_t event[5];
    while (bs_window_poll(id,event,5)) {
      if (event[0]==7 || (event[0]==1 && event[1]==SDL_SCANCODE_ESCAPE)) quit=true;
      if (event[0]==1 && event[1]==SDL_SCANCODE_D) load=!load;
      if (event[0]==1 && event[1]==SDL_SCANCODE_S) swap=!swap;
      if (silk && event[0]==9) {
        int px,py;
        SDL_GetMouseState(&px,&py);
        if (px>=0 && px<512 && py>=0 && py<320) { x=px; y=py; }
      }
      if (silk && event[0]==1) {
        if (event[1]==SDL_SCANCODE_SPACE) { playing=!playing; last=SDL_GetTicks(); }
        if (event[1]==SDL_SCANCODE_LEFT && ms>=20) ms-=20;
        if (event[1]==SDL_SCANCODE_RIGHT) ms+=20;
        if (event[1]==SDL_SCANCODE_E) flags^=1;
        if (event[1]==SDL_SCANCODE_T) flags^=2;
        if (event[1]==SDL_SCANCODE_D) flags^=4;
        if (event[1]==SDL_SCANCODE_S) flags^=8;
      }
      if (dust && event[0]==3 && event[1]>=0 && event[1]<512 && event[2]>=0 && event[2]<320) {
        x=event[1];
        y=event[2];
        radius=124;
      }
      if (dust && event[0]==1) {
        if (event[1]==SDL_SCANCODE_SPACE) tick=(tick+1)%256;
        if (event[1]==SDL_SCANCODE_A) { radius=640; x=256; y=160; }
        if (event[1]==SDL_SCANCODE_N) candidates=candidates==2560?0:candidates==0?769:2560;
      }
      if (canopy && event[0]==1) {
        if (event[1]==SDL_SCANCODE_F) mode=(mode+1)%3;
        if (event[1]==SDL_SCANCODE_B) { split^=1; update_map=true; }
        if (event[1]==SDL_SCANCODE_RIGHT && sun<32) sun++;
        if (event[1]==SDL_SCANCODE_LEFT && sun) sun--;
      }
      dirty=true;
    }
    if (playing) {
      Uint32 now=SDL_GetTicks();
      ms=(ms+now-last)%12000;
      last=now;
      dirty=true;
    }
    if (!dirty || quit || bs_window_suspended(id)) { SDL_Delay(10); continue; }
    WGPUSurfaceTexture frame=WGPU_SURFACE_TEXTURE_INIT;
    wgpuSurfaceGetCurrentTexture(surface,&frame);
    if (frame.status==WGPUSurfaceGetCurrentTextureStatus_SuccessOptimal ||
        frame.status==WGPUSurfaceGetCurrentTextureStatus_SuccessSuboptimal) {
      WGPUTextureView view=wgpuTextureCreateView(frame.texture,NULL);
      n=silk?silk_plan(ops,32,data,2064,1,ms,x,y,flags):dust?dust_plan(ops,24,data,2624,1,x,y,radius,tick,candidates,0):
        canopy?canopy_plan(ops,40,data,160,update_map?1:3,mode,sun,split,0):graph_plan(ops,24,data,278,1,load,swap);
      CHECK(view && gfx_issue(&ctx,ops,n,data,silk?8256:dust?32:canopy?16:0,shaders,count,view));
      wgpuTextureViewRelease(view);
      CHECK(wgpuSurfacePresent(surface)==WGPUStatus_Success);
      char title[96];
      if (silk) snprintf(title,sizeof title,"Silk | %u ms | Flags %u",ms,flags);
      else if (dust) snprintf(title,sizeof title,"Aperture | %u,%u | Step %u | %u",x,y,tick,candidates);
      else if (canopy) snprintf(title,sizeof title,"Canopy | F: %s | B: %u | Sun %u",
                           mode==0?"hard":mode==1?"linear":"wide",split?15:1,sun);
      else snprintf(title,sizeof title,"Print layers | D: %s | S: %s",load?"loaded":"cleared",swap?"mint":"coral");
      SDL_SetWindowTitle(bs_window_borrow(id),title);
      update_map=false;
      dirty=false;
    } else {
      CHECK(frame.status==WGPUSurfaceGetCurrentTextureStatus_Timeout ||
            frame.status==WGPUSurfaceGetCurrentTextureStatus_Outdated);
    }
    if (frame.texture) wgpuTextureRelease(frame.texture);
    if (frame.status==WGPUSurfaceGetCurrentTextureStatus_Outdated) wgpuSurfaceConfigure(surface,&config);
  }
  n=silk?silk_plan(ops,32,data,2064,2,ms,x,y,flags):dust?dust_plan(ops,24,data,2624,2,0,0,0,0,0,0):
    canopy?canopy_plan(ops,40,data,160,2,0,0,0,0):graph_plan(ops,24,data,278,2,0,0);
  CHECK(gfx_issue(&ctx,ops,n,NULL,0,shaders,count,NULL) && !ctx.live);
  gfx_commands_close(&ctx);
  wgpuSurfaceUnconfigure(surface);
  wgpuSurfaceRelease(surface);
  capture_close(c);
  bs_window_close(id);
}
