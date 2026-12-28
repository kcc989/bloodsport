#define _POSIX_C_SOURCE 200809L
#include "panel.h"

static void save(Capture c, WGPUCommandEncoder enc, const char *name) {
  const unsigned char *rgba=capture_read(c,enc);
  FILE *file=fopen(name,"wb");
  CHECK(file && fwrite(rgba,4,c.width*c.height,file)==c.width*c.height && !fclose(file));
  wgpuBufferUnmap(c.readback);
}

int main(void) {
  unsigned char bpsc[328];
  uint32_t ids[6]={0};
  CHECK(lab_scene(bpsc,328)==328 && !lab_open(bpsc,327,ids,6));
  CHECK(lab_open(bpsc,328,ids,6) && !lab_open(bpsc,328,ids,6));

  Capture c=capture_open(960,640);
  Panel panel={0};
  panel_open(&panel,c,WGPUTextureFormat_RGBA8Unorm);
  CHECK(post_resize(&panel.post,960,640));
  WGPUTextureView resident=panel.post.view;
  const struct {
    const char *name;
    unsigned ticks, x, y, selected, wire, effect;
    float orbit;
  } frames[]={
    {"start.rgba",0,0,0,0,1,1,0},
    {"pick.rgba",0,480,320,3,1,1,0},
    {"motion.rgba",8,0,0,3,1,1,0},
    {"solid.rgba",0,0,0,3,0,1,0},
    {"bypass.rgba",0,0,0,3,0,0,0},
    {"plain.rgba",0,0,0,3,0,0,0.25f},
    {"miss.rgba",0,80,100,0,0,0,0},
  };
  for (unsigned i=0;i<sizeof frames/sizeof frames[0];i++) {
    const typeof(*frames) f=frames[i];
    if (i==6) {
      CHECK(lab_close(ids,6) && !lab_close(ids,6));
      CHECK(lab_open(bpsc,328,ids,6));
    }
    WGPUCommandEncoder enc=panel_frame(&panel,c.view,ids,960,640,f.orbit,f.ticks,f.x!=0,f.x,f.y,f.wire,f.effect);
    CHECK(ids[5]==f.selected && panel.post.view==resident);
    CHECK(!post_encode(&panel.post,enc,panel.post.view,0) && !post_encode(&panel.post,enc,c.view,2));
    save(c,enc,f.name);
    if (i==5) {
      Capture raw=c;
      raw.texture=panel.post.texture;
      save(raw,wgpuDeviceCreateCommandEncoder(c.device,NULL),"raw.rgba");
    }
  }
  CHECK(lab_close(ids,6));
  CHECK(!post_resize(&panel.post,0,640) && panel.post.view==resident);
  CHECK(post_resize(&panel.post,751,515) && panel.post.view!=resident);
  panel_close(&panel);
  panel_close(&panel);
  CHECK(!post_resize(&panel.post,1,1));
  capture_close(c);
}
