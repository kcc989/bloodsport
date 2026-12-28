#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"

static const char scene[]={
#embed "orbit.wgsl"
},extract[]={
#embed "bloom.wgsl" suffix(,)
#embed "bloom_extract.wgsl"
},reduce[]={
#embed "bloom.wgsl" suffix(,)
#embed "bloom_reduce.wgsl"
},expand[]={
#embed "bloom.wgsl" suffix(,)
#embed "bloom_expand.wgsl"
},grade[]={
#embed "shadow.wgsl" suffix(,)
#embed "bloom.wgsl" suffix(,)
#embed "bloom_grade.wgsl"
};
static const WGPUStringView code[]={{scene,sizeof scene},{extract,sizeof extract},
    {reduce,sizeof reduce},{expand,sizeof expand},{grade,sizeof grade}};

int main(void) {
  Capture c=capture_open(641,361);
  WGPULimits l=WGPU_LIMITS_INIT;
  CHECK(wgpuDeviceGetLimits(c.device,&l)==WGPUStatus_Success);
  CHECK(l.maxTextureDimension2D>=641 && l.maxSampledTexturesPerShaderStage>=2 &&
        l.maxSamplersPerShaderStage && l.maxUniformBuffersPerShaderStage &&
        l.maxColorAttachmentBytesPerSample>=8 && l.maxBindingsPerBindGroup>=4);
  GfxCommands ctx={.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                   .stream=tile_validate,.width=641,.height=361};
  gfx_Command ops[24];
  uint32_t data[8]={0};
  const unsigned cases[][4]={{0},{1,45,100,0},{2,0,100,0},{2,45,40,0},{1,45,100,1},{2,0,100,1},{1,45,100,0},{3}};
  for (unsigned i=0;i<8;i++) {
    const unsigned *p=cases[i];
    unsigned n=orbit_plan(ops,24,data,8,p[0],p[1],p[2],p[3]);
    CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,5,i && i<7?c.view:NULL));
    CHECK(ctx.live==(i==7?0:21));
    if (!i || i==7) continue;
    CHECK(!gfx_color_source(&ctx,1));
    static uint8_t image[641*361*4];
    CHECK(capture_rgba8(c,c.texture,image,sizeof image,704*361*4));
    char file[40];
    snprintf(file,sizeof file,"orbit-%u.rgba",i);
    FILE *f=fopen(file,"wb");
    CHECK(f && fwrite(image,1,sizeof image,f)==sizeof image && !fclose(f));
    if (i<=3) {
      unsigned phase=i==3?4:i;
      n=orbit_plan(ops,24,data,8,phase,45,100,0);
      for (int j=0;j<11;j++) {
        uint64_t t=monotonic_ns();
        CHECK(gfx_issue(&ctx,ops,n,data,sizeof data,code,5,c.view));
        wgpuDevicePoll(c.device,true,NULL);
        if (j) printf("orbit phase %u %.3f ms\n",phase,(monotonic_ns()-t)*1e-6);
      }
    }
  }
  gfx_commands_close(&ctx);
  capture_close(c);
}
