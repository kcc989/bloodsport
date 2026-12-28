#pragma once
#include "map.h"
#include "capture.h"
#include "list.h"

typedef struct {
  DrawList list;
  DrawMesh mesh[3];
  DrawMaterial material[7];
  DrawTarget target;
  float route[64];
  size_t length;
  bool uploaded;
} Scene;

static void scene_open(Scene *s, Capture c, WGPUTextureFormat format) {
  unsigned char glb[4096];
  FILE *file=fopen("web/cube.glb","rb");
  CHECK(file);
  size_t size=fread(glb,1,sizeof glb,file);
  CHECK(feof(file) && !ferror(file) && !fclose(file));
  file=fopen("web/path.bin","rb");
  CHECK(file);
  s->length=fread(s->route,4,64,file);
  CHECK(!ferror(file) && !fclose(file) && s->length==16);
  float xyz[90];
  uint32_t ix[60];
  gfx_Solid colors[7];
  CHECK(map_setup(glb,size,xyz,90,ix,60,colors,7));
  CHECK(dl_open(&s->list,c.device,c.queue,format,82));
  CHECK(dl_mesh(&s->list,&s->mesh[0],xyz,72,ix,36));
  CHECK(dl_mesh(&s->list,&s->mesh[1],xyz+72,18,ix+36,24));
  CHECK(dl_lines(&s->list,&s->mesh[2],64));
  for (int i=0;i<7;i++) CHECK(dl_material(&s->list,&s->material[i],colors[i]));
}

static WGPUCommandEncoder scene_frame(Scene *s, WGPUTextureView output, uint32_t w, uint32_t h,
                                     float progress, float orbit, bool debug) {
  gfx_DrawPass pass;
  gfx_Draw draws[82];
  float lines[192];
  unsigned n=map_frame(s->route,s->length,&pass,1,draws,82,lines,192,w,h,progress,orbit,debug);
  CHECK(n && dl_resize(&s->list,&s->target,w,h));
  if (debug && !s->uploaded) {
    CHECK(dl_update(&s->mesh[2],lines,(s->length/2-1)*6));
    s->uploaded=true;
  }
  WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(s->list.device,NULL);
  CHECK(dl_encode(&s->list,enc,&s->target,output,&pass,draws,n,s->mesh,3,s->material,7));
  return enc;
}

static void scene_close(Scene *s) {
  for (int i=0;i<7;i++) dl_material_close(&s->material[i]);
  for (int i=0;i<3;i++) dl_mesh_close(&s->mesh[i]);
  dl_target_close(&s->target);
  dl_close(&s->list);
  *s=(Scene){0};
}
