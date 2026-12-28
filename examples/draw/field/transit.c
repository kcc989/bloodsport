#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"

static const char scene[]={
#embed "city.wgsl" suffix(,)
#embed "tram.wgsl" suffix(,)
#embed "transit.wgsl"
},motion[]={
#embed "tram.wgsl" suffix(,)
#embed "velocity.wgsl"
},resolve[]={
#embed "temporal.wgsl"
},display[]={
#embed "shadow.wgsl" suffix(,)
#embed "encode.wgsl"
};
static const WGPUStringView code[]={{scene,sizeof scene},{motion,sizeof motion},
    {resolve,sizeof resolve},{display,sizeof display}};

int main(void) {
  Capture c=capture_open(320,192);
  WGPULimits l=WGPU_LIMITS_INIT;
  CHECK(wgpuDeviceGetLimits(c.device,&l)==WGPUStatus_Success);
  CHECK(l.maxTextureDimension2D>=640 && l.maxSampledTexturesPerShaderStage>=3 &&
        l.maxUniformBuffersPerShaderStage && l.maxColorAttachmentBytesPerSample>=8 &&
        l.maxBindingsPerBindGroup>=4);
  for(unsigned scale=1;scale<=2;scale++) {
    capture_resize(&c,320*scale,192*scale);
    GfxCommands ctx={.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                     .stream=tile_validate,.width=c.width,.height=c.height};
    gfx_Command ops[24];
    uint32_t data[12]={0};
    unsigned n=transit_plan(ops,24,data,12,0,scale,0,1,0);
    CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,4,NULL) && ctx.live==17);
    for(unsigned mode=0;mode<5;mode++) {
      for(unsigned frame=0;frame<16;frame++) {
        uint64_t t=monotonic_ns();
        n=transit_plan(ops,24,data,12,1,scale,frame,mode,0);
        CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,4,c.view));
        wgpuDevicePoll(c.device,true,NULL);
        if(frame%8) printf("transit %u %u %.3f ms\n",scale,mode,(monotonic_ns()-t)*1e-6);
        static uint8_t image[640*384*4];
        size_t bytes=c.width*c.height*4;
        CHECK(capture_rgba8(c,c.texture,image,bytes,bytes));
        char path[64];
        snprintf(path,sizeof path,"transit-%u-%u-%u.rgba",scale,mode,frame);
        FILE *f=fopen(path,"wb");
        CHECK(f && fwrite(image,1,bytes,f)==bytes && !fclose(f));
      }
    }
    // Force a mid-sequence reset and compare to the raw current sample.
    static uint8_t actual[640*384*4],raw[sizeof actual];
    size_t bytes=c.width*c.height*4;
    for(unsigned mode=0;mode<2;mode++) {
      n=transit_plan(ops,24,data,12,1,scale,7,mode,1);
      CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,4,c.view));
      CHECK(capture_rgba8(c,c.texture,mode?actual:raw,bytes,bytes));
    }
    CHECK(!memcmp(actual,raw,bytes));
    n=transit_plan(ops,24,data,12,2,scale,0,1,0);
    CHECK(n && gfx_issue(&ctx,ops,n,NULL,0,code,4,NULL) && !ctx.live);
    gfx_commands_close(&ctx);
  }
  capture_close(c);
}
