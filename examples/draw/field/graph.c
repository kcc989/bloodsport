#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"

static void save(Capture c,WGPUTexture source,const char *name) {
  static uint8_t bytes[512*320*4];
  size_t length=4*wgpuTextureGetWidth(source)*wgpuTextureGetHeight(source);
  CHECK(capture_rgba8(c,source,bytes,sizeof bytes,sizeof bytes));
  FILE *f=fopen(name,"wb");
  CHECK(f && fwrite(bytes,1,length,f)==length && !fclose(f));
}

int main(void) {
  static const char quad[]={
#embed "quad.wgsl"
  },wash[]={
#embed "wash.wgsl"
  },weave[]={
#embed "weave.wgsl"
  },present[]={
#embed "present.wgsl"
  };
  const WGPUStringView code[]={{quad,sizeof quad},{wash,sizeof wash},{weave,sizeof weave},{present,sizeof present}};
  Capture c=capture_open(512,320);
  WGPULimits limits=WGPU_LIMITS_INIT;
  CHECK(wgpuDeviceGetLimits(c.device,&limits)==WGPUStatus_Success);
  CHECK(limits.maxColorAttachments>=2 && limits.maxDynamicUniformBuffersPerPipelineLayout &&
        limits.minUniformBufferOffsetAlignment<=256 && limits.maxStorageTexturesPerShaderStage);
  GfxCommands ctx={.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                   .stream=tile_validate,.width=512,.height=320};
  gfx_Command ops[24];
  uint32_t data[272]={0};
  unsigned n=graph_plan(ops,24,data,272,0,0,0);
  CHECK(n==19 && gfx_issue(&ctx,ops,n,data,sizeof data,code,4,NULL) && ctx.live==15);
  CHECK(!gfx_color_source(&ctx,4));
  const char *names[]={"loaded.rgba","cleared.rgba","swapped.rgba"};
  for (unsigned i=0;i<3;i++) {
    n=graph_plan(ops,24,data,272,1,i!=1,i==2);
    CHECK(n==22);
    if (!i) {
      CHECK(!gfx_issue(&ctx,ops,n,NULL,0,code,4,NULL));
      ops[14].id=1024;
      CHECK(!gfx_issue(&ctx,ops,n,NULL,0,code,4,c.view));
      CHECK(!gfx_color_source(&ctx,4));
      ops[14].id=768;
    }
    CHECK(gfx_issue(&ctx,ops,n,NULL,0,code,4,c.view));
    save(c,c.texture,names[i]);
    if (!i) {
      save(c,gfx_color_source(&ctx,4),"base.rgba");
      save(c,gfx_color_source(&ctx,5),"accent.rgba");
      save(c,gfx_storage_source(&ctx,7),"woven.rgba");
      CHECK(!gfx_issue(&ctx,ops+12,n-12,NULL,0,code,4,c.view));
    }
  }
  gfx_Command discard[]={{.code=13,.id=4,.args={0,0,3,0,0,0}},{.code=14},{.code=11}};
  CHECK(gfx_issue(&ctx,discard,3,NULL,0,code,4,NULL));
  CHECK(!gfx_color_source(&ctx,4));
  n=graph_plan(ops,24,data,272,2,0,0);
  CHECK(n==16 && gfx_issue(&ctx,ops,n,NULL,0,code,4,NULL) && !ctx.live);
  gfx_commands_close(&ctx);
  capture_close(c);
}
