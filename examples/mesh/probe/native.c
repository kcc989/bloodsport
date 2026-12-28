#define _POSIX_C_SOURCE 200809L
#include "lab.h"
#include "capture.h"
#include "list.h"
#include "post.h"

static void save(Capture c, WGPUCommandEncoder enc, const char *name) {
  const unsigned char *rgba=capture_read(c,enc);
  FILE *file=fopen(name,"wb");
  CHECK(file && fwrite(rgba,4,c.width*c.height,file)==c.width*c.height && !fclose(file));
  wgpuBufferUnmap(c.readback);
}

int main(void) {
  unsigned char glb[4096], bpsc[328];
  FILE *file=fopen("web/cube.glb","rb");
  CHECK(file);
  size_t size=fread(glb,1,sizeof glb,file);
  CHECK(feof(file) && !ferror(file) && !fclose(file));
  float xyz[90],lines[288];
  uint32_t ix[60], ids[6]={0};
  gfx_Solid colors[7];
  CHECK(map_setup(glb,size,xyz,90,ix,60,colors,7));
  CHECK(lab_scene(bpsc,328)==328 && !lab_open(bpsc,327,ids,6));
  CHECK(lab_open(bpsc,328,ids,6) && !lab_open(bpsc,328,ids,6));

  Capture c=capture_open(960,640);
  DrawList list={0};
  DrawMesh meshes[3]={0};
  DrawMaterial paints[7]={0};
  DrawTarget target={0};
  PostTarget post={0};
  WGPUTextureFormat format=WGPUTextureFormat_RGBA8Unorm;
  CHECK(dl_open(&list,c.device,c.queue,format,8));
  CHECK(dl_mesh(&list,&meshes[0],xyz,72,ix,36));
  CHECK(dl_mesh(&list,&meshes[1],xyz+72,18,ix+36,24));
  CHECK(dl_lines(&list,&meshes[2],96));
  for (int i=0;i<7;i++) CHECK(dl_material(&list,&paints[i],colors[i]));
  static const char shader[]={
#embed "edges.wgsl"
  };
  const char *names[]={"plain","contour"};
  WGPUStringView source={shader,sizeof shader};
  CHECK(post_open(&post,c.device,format,source,names,2));
  CHECK(!post_open(&post,c.device,format,source,names,2));
  CHECK(post_resize(&post,960,640) && dl_resize(&list,&target,960,640));
  WGPUTextureView resident=post.view;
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
    gfx_DrawPass pass;
    gfx_Draw draws[8];
    unsigned n=lab_frame(ids,6,&pass,1,draws,8,lines,288,960,640,f.orbit,f.ticks,
                         f.x!=0,f.x,f.y,f.wire);
    CHECK(n==7+f.wire && ids[5]==f.selected);
    if (f.wire) CHECK(draws[7].count==72 && dl_update(&meshes[2],lines,216));
    CHECK(post_resize(&post,960,640) && post.view==resident);
    WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
    CHECK(dl_encode(&list,enc,&target,post.view,&pass,draws,n,meshes,3,paints,7));
    CHECK(!post_encode(&post,enc,post.view,0) && !post_encode(&post,enc,c.view,2));
    CHECK(post_encode(&post,enc,c.view,f.effect));
    save(c,enc,f.name);
    if (i==5) {
      Capture raw=c;
      raw.texture=post.texture;
      save(raw,wgpuDeviceCreateCommandEncoder(c.device,NULL),"raw.rgba");
    }
  }
  CHECK(lab_close(ids,6));
  CHECK(!post_resize(&post,0,640) && post.view==resident);
  CHECK(post_resize(&post,751,515) && post.view!=resident);
  post_close(&post);
  post_close(&post);
  CHECK(!post_resize(&post,1,1));
  for (int i=0;i<7;i++) dl_material_close(&paints[i]);
  for (int i=0;i<3;i++) dl_mesh_close(&meshes[i]);
  dl_target_close(&target);
  dl_close(&list);
  capture_close(c);
}
