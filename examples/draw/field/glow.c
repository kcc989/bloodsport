#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"
#include "silk_shaders.h"

static const char grade[]={
#embed "shadow.wgsl" suffix(,)
#embed "glow.wgsl"
},extract[]={
#embed "bloom.wgsl" suffix(,)
#embed "bloom_extract.wgsl"
},reduce[]={
#embed "bloom.wgsl" suffix(,)
#embed "bloom_reduce.wgsl"
},expand[]={
#embed "bloom.wgsl" suffix(,)
#embed "bloom_expand.wgsl"
},linear[]={
#embed "bloom.wgsl" suffix(,)
#embed "bloom_linear.wgsl"
},meter[]={
#embed "meter.wgsl"
};
static const WGPUStringView code[]={{pattern,sizeof pattern},{cloth,sizeof cloth},{streaks,sizeof streaks},
    {grade,sizeof grade},{extract,sizeof extract},{reduce,sizeof reduce},{expand,sizeof expand},
    {linear,sizeof linear},{meter,sizeof meter}};

static void save(unsigned level,unsigned i,const char *ext,const void *bytes,size_t count) {
  char path[64];
  snprintf(path,sizeof path,"glow-%u-%u.%s",level,i,ext);
  FILE *f=fopen(path,"wb");
  CHECK(f && fwrite(bytes,1,count,f)==count && !fclose(f));
}

int main(void) {
  Capture c=capture_open(512,320);
  silk_limits(c);
  WGPULimits l=WGPU_LIMITS_INIT;
  CHECK(wgpuDeviceGetLimits(c.device,&l)==WGPUStatus_Success);
  CHECK(l.maxStorageBufferBindingSize>=2621440 && l.maxColorAttachmentBytesPerSample>=8);
  for (unsigned level=1;level<=3;level++) {
    GfxCommands ctx={.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                     .stream=tile_validate,.width=512,.height=320};
    gfx_Command ops[64];
    uint32_t data[2068]={0};
    unsigned n=glow_plan(ops,64,data,2068,0,level,0,0,0);
    CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,9,NULL) && ctx.live==31+4*level);
    const unsigned states[][4]={{1,1100,55,100},{2,1100,55,50},{2,1100,0,100},{1,1550,55,100}};
    for (unsigned i=0;i<4;i++) {
      const unsigned *p=states[i];
      n=glow_plan(ops,64,data,2068,p[0],level,p[1],p[2],p[3]);
      CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,9,c.view));
      static uint8_t image[512*320*4],pairs[512*320*16];
      CHECK(capture_rgba8(c,c.texture,image,sizeof image,sizeof image));
      save(level,i,"rgba",image,sizeof image);
      n=glow_plan(ops,64,data,2068,3,level,0,0,0);
      CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,9,NULL));
      CHECK(capture_buffer(c,gfx_buffer_source(&ctx,25),0,pairs,sizeof pairs,sizeof pairs));
      save(level,i,"pairs",pairs,sizeof pairs);
    }
    n=glow_plan(ops,64,data,2068,5,level,1550,55,100);
    for(int j=0;j<11;j++) {
      uint64_t t=monotonic_ns();
      CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,9,c.view));
      wgpuDevicePoll(c.device,true,NULL);
      if(j) printf("glow %u %.3f ms\n",level,(monotonic_ns()-t)*1e-6);
    }
    n=glow_plan(ops,64,data,2068,4,level,0,0,0);
    CHECK(n && gfx_issue(&ctx,ops,n,NULL,0,code,9,NULL) && !ctx.live);
    gfx_commands_close(&ctx);
  }
  capture_close(c);
}
