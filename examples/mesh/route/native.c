#define _POSIX_C_SOURCE 200809L
#include "scene.h"

static void capture(Scene *s, Capture c, const char *name, float progress, float orbit, bool debug) {
  WGPUCommandEncoder enc=scene_frame(s,c.view,c.width,c.height,progress,orbit,debug);
  const unsigned char *rgba=capture_read(c,enc);
  FILE *f=fopen(name,"wb");
  CHECK(f && fwrite(rgba,4,c.width*c.height,f)==c.width*c.height && !fclose(f));
  wgpuBufferUnmap(c.readback);
}

static void rejection_tests(Scene *s, Capture c) {
  float xyz[6]={0};
  uint32_t bad[3]={0,1,2};
  DrawMaterial paint={0};
  gfx_Solid color={{0,1,0,1}};
  CHECK(dl_material(&s->list,&paint,color));
  color.color[0]=1;
  CHECK(dl_paint(&paint,color));
  dl_material_close(&paint);
  CHECK(!dl_paint(&paint,color));
  DrawMesh dead={0};
  CHECK(!dl_mesh(&s->list,&dead,xyz,6,bad,3));
  CHECK(dl_lines(&s->list,&dead,2));
  CHECK(!dl_update(&dead,xyz,3));
  CHECK(!dl_update(&dead,xyz,12));
  CHECK(dl_update(&dead,xyz,6));
  dl_mesh_close(&dead);
  CHECK(!dl_update(&dead,xyz,6));
  CHECK(!dl_resize(&s->list,&s->target,0,640));
  CHECK(dl_resize(&s->list,&s->target,c.width,c.height));
  gfx_DrawPass pass;
  gfx_Draw draws[82];
  float lines[192];
  CHECK(map_frame(s->route,s->length,&pass,1,draws,82,lines,192,c.width,c.height,0,0,0));
  WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
  draws[0].first=UINT32_MAX;
  CHECK(!dl_encode(&s->list,enc,&s->target,c.view,&pass,draws,1,s->mesh,3,s->material,7));
  draws[0].first=0;
  draws[0].material=7;
  CHECK(!dl_encode(&s->list,enc,&s->target,c.view,&pass,draws,1,s->mesh,3,s->material,7));
  wgpuCommandEncoderRelease(enc);
}

int main(void) {
  Scene s={0};
  Capture c=capture_open(960,640);
  scene_open(&s,c,WGPUTextureFormat_RGBA8Unorm);
  rejection_tests(&s,c);
  WGPUBuffer resident=s.mesh[0].vertices;
  WGPUTextureView depth=s.target.depth;
  capture(&s,c,"start.rgba",0.25,0,true);
  capture(&s,c,"moved.rgba",0.75,0,true);
  capture(&s,c,"hidden.rgba",0.75,0,false);
  CHECK(s.target.depth==depth);
  capture_resize(&c,768,512);
  capture(&s,c,"resized.rgba",0.75,0.25,false);
  CHECK(s.mesh[0].vertices==resident && s.target.width==768);
  scene_close(&s);
  scene_close(&s);
  capture_close(c);
  c=capture_open(768,512);
  scene_open(&s,c,WGPUTextureFormat_RGBA8Unorm);
  capture(&s,c,"restored.rgba",0.75,0.25,false);
  scene_close(&s);
  capture_close(c);
}
