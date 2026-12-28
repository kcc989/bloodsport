// Optional SDL host. The same Blood program and GPU passes serve capture and presentation.
#define _POSIX_C_SOURCE 200809L
#include "panel.h"
#include "window.h"
#include "surface.h"

typedef struct {
  uint32_t ids[6];
  unsigned char bpsc[328];
  float orbit,x,y;
  bool wire,effect,playing,click,save;
  unsigned generation,tick,pending;
  uint64_t debt;
} State;

static void reset(State *s) {
  if (s->ids[0]) CHECK(lab_close(s->ids,6));
  CHECK(lab_open(s->bpsc,328,s->ids,6));
  s->orbit=0;
  s->click=s->playing=false;
  s->debt=s->tick=s->pending=0;
}

// A single explicit capture. Never map the presentation image.
static bool snapshot(Capture c,PostTarget *p) {
  uint32_t pitch=(4*p->width+255u)&~255u;
  WGPUBufferDescriptor desc=WGPU_BUFFER_DESCRIPTOR_INIT;
  desc.size=(uint64_t)pitch*p->height;
  if (desc.size>(32u<<20)) return false;
  desc.usage=WGPUBufferUsage_CopyDst|WGPUBufferUsage_MapRead;
  c.readback=wgpuDeviceCreateBuffer(c.device,&desc);
  CHECK(c.readback);
  c.width=p->width;
  c.height=p->height;
  c.texture=p->texture;
  const unsigned char *pixels=capture_read_padded(c,wgpuDeviceCreateCommandEncoder(c.device,NULL),pitch);
  FILE *file=fopen("snapshot.rgba","wb");
  bool ok=file!=NULL;
  for (unsigned y=0;y<p->height && ok;y++)
    ok=fwrite(pixels+y*pitch,4,p->width,file)==p->width;
  if (file && fclose(file)) ok=false;
  wgpuBufferUnmap(c.readback);
  wgpuBufferRelease(c.readback);
  return ok;
}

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

  Panel scene={0};
  panel_open(&scene,c,config.format);
  bool restart=false, dirty=true, configure=true, configured=false, quit=false;
  uint64_t last=bs_window_now_ns();
  while (!quit && !restart) {
    int w,h,words[5];
    while (bs_window_poll(id,words,5)) {
      int tag=words[0], code=words[1];
      if (tag==7 || (tag==1 && code==SDL_SCANCODE_ESCAPE)) quit=true;
      if (tag==1 && code==SDL_SCANCODE_F5) restart=true;
      if (tag==1 && code==SDL_SCANCODE_R) reset(state);
      if (tag==1 && code==SDL_SCANCODE_W) state->wire=!state->wire;
      if (tag==1 && code==SDL_SCANCODE_C) state->effect=!state->effect;
      if (tag==1 && code==SDL_SCANCODE_S) state->save=true;
      if (tag==1 && code==SDL_SCANCODE_SPACE) {
        state->playing=!state->playing;
        state->debt=0;
      }
      if (tag==1 && code==SDL_SCANCODE_N) {
        state->playing=false;
        if (state->pending<8) state->pending++;
      }
      if (tag==1 && code==SDL_SCANCODE_RIGHT) state->orbit=SDL_min(1,state->orbit+0.25f);
      if (tag==1 && code==SDL_SCANCODE_LEFT) state->orbit=SDL_max(-1,state->orbit-0.25f);
      if (tag==9 && code==SDL_BUTTON_LEFT) {
        int x,y;
        SDL_GetMouseState(&x,&y);
        SDL_GetWindowSize(window,&w,&h);
        if (x>=0 && x<w && y>=0 && y<h) {
          state->x=(float)x/w;
          state->y=(float)y/h;
          state->click=true;
        }
      }
      dirty=true;
    }
    if (quit || restart) break;
    uint64_t now=bs_window_now_ns();
    SDL_GetWindowSizeInPixels(window,&w,&h);
    bool visible=w && h && !(SDL_GetWindowFlags(window)&SDL_WINDOW_MINIMIZED);
    if (state->playing && visible) {
      state->debt+=SDL_min(now-last,100000000ull)*60;
      state->pending=SDL_min(8,state->pending+state->debt/1000000000ull);
      state->debt%=1000000000ull;
      if (state->pending) dirty=true;
    }
    last=now;
    if ((!dirty && !configure) || !visible) {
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
      WGPUCommandEncoder enc=panel_frame(&scene,output,state->ids,w,h,state->orbit,state->pending,
          state->click,state->x*w,state->y*h,state->wire,state->effect);
      state->tick+=state->pending;
      state->pending=0;
      state->click=false;
      WGPUCommandBuffer cmd = wgpuCommandEncoderFinish(enc, NULL);
      wgpuQueueSubmit(c.queue, 1, &cmd);
      wgpuCommandBufferRelease(cmd);
      wgpuCommandEncoderRelease(enc);
      wgpuTextureViewRelease(output);
      CHECK(wgpuSurfacePresent(surface) == WGPUStatus_Success);
      if (state->save) {
        if (!snapshot(c,&scene.post)) fprintf(stderr,"Snapshot failed or exceeds 32 MiB\n");
        state->save=false;
      }
      char title[160];
      snprintf(title,sizeof title,"Probe | %u | %dx%d | Tick %u | Pick %u | %s %s | %s",
               state->generation,w,h,state->tick,state->ids[5],
               state->wire?"wire":"solid",state->effect?"contour":"plain",
               state->playing?"playing":"paused");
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
  panel_close(&scene);
  wgpuSurfaceRelease(surface);
  capture_close(c);
  return restart && !quit;
}

int main(void) {
  uint32_t id=bs_window_open(960,640);
  CHECK(id);
  State state={.wire=true,.effect=true,.generation=1};
  CHECK(lab_scene(state.bpsc,328)==328);
  reset(&state);
  while (run(id,&state)) state.generation++;
  CHECK(lab_close(state.ids,6));
  bs_window_close(id);
}
