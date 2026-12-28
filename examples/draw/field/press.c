#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"

int main(void) {
  static const char compute[]={
#embed "press.wgsl"
  },stamp[]={
#embed "stamp.wgsl"
  },copy[]={
#embed "copy.wgsl"
  };
  const WGPUStringView shaders[]={{compute,sizeof compute},{stamp,sizeof stamp},{copy,sizeof copy}};
  Capture c=capture_open(512,320);
  WGPULimits limits=WGPU_LIMITS_INIT;
  CHECK(wgpuDeviceGetLimits(c.device,&limits)==WGPUStatus_Success);
  CHECK(limits.maxTextureArrayLayers>=3 && limits.maxSampledTexturesPerShaderStage>=3);
  CHECK(limits.maxDynamicUniformBuffersPerPipelineLayout>=2 && limits.minUniformBufferOffsetAlignment<=256);
  GfxCommands ctx={.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                   .stream=tile_validate,.width=512,.height=320};
  gfx_Command ops[28];
  uint32_t data[80]={0};
  unsigned n=press_plan(ops,28,data,80,0,0,0);
  CHECK(n==22 && gfx_issue(&ctx,ops,n,data,sizeof data,shaders,3,NULL) && ctx.live==19);
  const char *names[]={"coral","mint","iris","inverted"};
  const uint32_t palette[]={0xff4b77ef,0xffaecf25,0xfff59d92};
  for (unsigned i=0;i<4;i++) {
    unsigned level=i%3;
    n=press_plan(ops,28,data,80,1,level,i<3);
    CHECK(n==19);
    if (!i) {
      ops[13].args[0]=1024;
      CHECK(!gfx_issue(&ctx,ops,n,data,4,shaders,3,c.view));
      ops[13].args[0]=768;
      CHECK(!gfx_color_source(&ctx,19));
    }
    CHECK(gfx_issue(&ctx,ops,n,data,4,shaders,3,c.view));
    uint32_t result[16],uniform[256],expected[]={palette[level],0,0,0,0xff00d8ff,0,0,0,72,108,0,8,0,0,0,0};
    WGPUBuffer src=gfx_buffer_source(&ctx,3);
    CHECK(!capture_buffer(c,src,0,result,64,63) && !capture_buffer(c,src,2,result,16,16));
    CHECK(capture_buffer(c,src,0,result,sizeof result,64) && !memcmp(result,expected,64));
    CHECK(capture_buffer(c,gfx_buffer_source(&ctx,4),0,uniform,sizeof uniform,1024));
    const uint32_t shape[]={68,80,44,2};
    for (unsigned j=0;j<256;j++) {
      unsigned slot=j/64,k=j%64;
      CHECK(uniform[j]==(k>=4?0:slot==3?shape[k]:expected[slot*4+k]));
    }
    static unsigned char pixels[512*320*4],resolved[512*320*4];
    CHECK(capture_rgba8(c,c.texture,pixels,sizeof pixels,sizeof pixels));
    CHECK(capture_rgba8(c,gfx_color_source(&ctx,19),resolved,sizeof resolved,sizeof resolved));
    CHECK(!memcmp(pixels,resolved,sizeof pixels));
    char path[80];
    snprintf(path,sizeof path,"%s.rgba",names[i]);
    FILE *f=fopen(path,"wb");
    CHECK(f && fwrite(pixels,1,sizeof pixels,f)==sizeof pixels && !fclose(f));
  }
  n=press_plan(ops,28,data,80,2,0,0);
  CHECK(gfx_issue(&ctx,ops,n,NULL,0,shaders,3,NULL) && !ctx.live);
  CHECK(!gfx_buffer_source(&ctx,3));
  gfx_commands_close(&ctx);
  capture_close(c);
}
