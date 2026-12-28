#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"

static void save(const char *name,const void *bytes,size_t length) {
  FILE *file=fopen(name,"wb");
  CHECK(file && fwrite(bytes,1,length,file)==length && !fclose(file));
}

int main(void) {
  static const char cs[]={
#embed "tiles.wgsl"
  };
  static const char fs[]={
#embed "surface.wgsl"
  };
  WGPUStringView shaders[]={{cs,sizeof cs},{fs,sizeof fs}};
  Capture c=capture_open(640,384);
  WGPULimits limits=WGPU_LIMITS_INIT;
  CHECK(wgpuDeviceGetLimits(c.device,&limits)==WGPUStatus_Success);
  CHECK(tile_support(limits.maxBindGroups,limits.maxStorageTexturesPerShaderStage,
                     limits.maxTextureDimension2D,limits.maxComputeInvocationsPerWorkgroup));
  CHECK(!tile_support(1,1,640,64));
  GfxCommands ctx={.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                   .stream=tile_validate,.width=640,.height=384};
  gfx_Command ops[17];
  uint32_t data[56]={0};
  unsigned n=tile_plan(ops,17,data,56,0,0,0);
  CHECK(n==17 && gfx_issue(&ctx,ops,n,data,sizeof data,shaders,2,NULL) && ctx.live==14);
  CHECK(!gfx_storage_source(&ctx,3));
  const char *names[]={"depth.rgba","flat.rgba","shift.rgba"};
  for (unsigned i=0;i<3;i++) {
    n=tile_plan(ops,17,data,56,1,i!=1,i==2?11:0);
    CHECK(n==4);
    if (!i) {
      CHECK(!gfx_issue(&ctx,ops+2,2,data,sizeof data,shaders,2,c.view));
      ctx.width=639;
      CHECK(!gfx_issue(&ctx,ops,n,data,sizeof data,shaders,2,c.view));
      ctx.width=640;
      gfx_Command upload={.code=7,.id=2,.args={0,160,48}};
      gfx_Command bad[]={upload,ops[1],ops[2],ops[3]};
      data[40]=8;
      CHECK(!gfx_issue(&ctx,bad,4,data,sizeof data,shaders,2,c.view));
      CHECK(!gfx_storage_source(&ctx,3));
    }
    CHECK(gfx_issue(&ctx,ops,n,data,sizeof data,shaders,2,c.view));
    const unsigned char *pixels=capture_read(c,wgpuDeviceCreateCommandEncoder(c.device,NULL));
    save(names[i],pixels,640*384*4);
    wgpuBufferUnmap(c.readback);
  }
  WGPUTexture src=gfx_storage_source(&ctx,3);
  unsigned char raw[127*64*4];
  CHECK(!capture_rgba8(c,src,raw,sizeof raw,32767));
  CHECK(capture_rgba8(c,src,raw,sizeof raw,32768));
  save("tiles.rgba",raw,sizeof raw);
  n=tile_plan(ops,17,data,56,2,0,0);
  CHECK(gfx_issue(&ctx,ops,n,data,sizeof data,shaders,2,NULL) && !ctx.live);
  CHECK(!gfx_storage_source(&ctx,3));
  gfx_commands_close(&ctx);
  capture_close(c);
}
