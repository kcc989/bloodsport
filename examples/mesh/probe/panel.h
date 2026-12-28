#pragma once
#include "lab.h"
#include "capture.h"
#include "list.h"
#include "post.h"


typedef struct {
  DrawList list;
  DrawMesh meshes[3];
  DrawMaterial paints[7];
  DrawTarget target;
  PostTarget post;
} Panel;

static void panel_open(Panel *s,Capture c,WGPUTextureFormat format) {
  unsigned char glb[4096];
  FILE *file=fopen("web/cube.glb","rb");
  CHECK(file);
  size_t size=fread(glb,1,sizeof glb,file);
  CHECK(feof(file) && !ferror(file) && !fclose(file));
  float xyz[90];
  uint32_t ix[60];
  gfx_Solid colors[7];
  CHECK(map_setup(glb,size,xyz,90,ix,60,colors,7));
  CHECK(dl_open(&s->list,c.device,c.queue,WGPUTextureFormat_RGBA8Unorm,8));
  CHECK(dl_mesh(&s->list,&s->meshes[0],xyz,72,ix,36));
  CHECK(dl_mesh(&s->list,&s->meshes[1],xyz+72,18,ix+36,24));
  CHECK(dl_lines(&s->list,&s->meshes[2],96));
  for (int i=0;i<7;i++) CHECK(dl_material(&s->list,&s->paints[i],colors[i]));
  static const char shader[]={
#embed "edges.wgsl"
  };
  const char *names[]={"plain","contour"};
  WGPUStringView source={shader,sizeof shader};
  CHECK(post_open(&s->post,c.device,format,source,names,2));
  CHECK(!post_open(&s->post,c.device,format,source,names,2));

}

static WGPUCommandEncoder panel_frame(Panel *s,WGPUTextureView out,uint32_t *ids,
    unsigned w,unsigned h,float orbit,unsigned ticks,bool click,float x,float y,bool wire,bool effect) {
  float lines[288];
  gfx_DrawPass pass;
  gfx_Draw draws[8];
  unsigned n=lab_frame(ids,6,&pass,1,draws,8,lines,288,w,h,orbit,ticks,click,x,y,wire);
  CHECK(n==7u+wire);
  if (wire) CHECK(draws[7].count==72 && dl_update(&s->meshes[2],lines,216));
  CHECK(post_resize(&s->post,w,h) && dl_resize(&s->list,&s->target,w,h));
  WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(s->list.device,NULL);
  CHECK(dl_encode(&s->list,enc,&s->target,s->post.view,&pass,draws,n,s->meshes,3,s->paints,7));
  CHECK(post_encode(&s->post,enc,out,effect));
  return enc;
}

static void panel_close(Panel *s) {
  post_close(&s->post);
  for (int i=0;i<7;i++) dl_material_close(&s->paints[i]);
  for (int i=0;i<3;i++) dl_mesh_close(&s->meshes[i]);
  dl_target_close(&s->target);
  dl_close(&s->list);
}
