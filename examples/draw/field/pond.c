#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"

static const char scene[]={
#embed "pond.wgsl"
},outline[]={
#embed "selection.wgsl"
},display[]={
#embed "shadow.wgsl" suffix(,)
#embed "encode.wgsl"
};
static const WGPUStringView code[]={{scene,sizeof scene},{outline,sizeof outline},{display,sizeof display}};

static void save(Capture c,WGPUTexture texture,unsigned i,const char *ext) {
  static uint8_t pixels[640*384*4];
  size_t bytes=c.width*c.height*4;
  CHECK(capture_rgba8(c,texture,pixels,bytes,bytes));
  char path[64];
  snprintf(path,sizeof path,"pond-%u-%u.%s",c.width,i,ext);
  FILE *f=fopen(path,"wb");
  CHECK(f && fwrite(pixels,1,bytes,f)==bytes && !fclose(f));
}

int main(void) {
  Capture c=capture_open(320,192);
  WGPULimits l=WGPU_LIMITS_INIT;
  CHECK(wgpuDeviceGetLimits(c.device,&l)==WGPUStatus_Success);
  CHECK(l.maxTextureDimension2D>=640 && l.maxSampledTexturesPerShaderStage>=3 &&
        l.maxUniformBuffersPerShaderStage && l.maxColorAttachmentBytesPerSample>=16 &&
        l.maxColorAttachments>=2 && l.maxBindingsPerBindGroup>=4);
  for(unsigned scale=1;scale<=2;scale++) {
    capture_resize(&c,320*scale,192*scale);
    GfxCommands ctx={.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                     .stream=tile_validate,.width=c.width,.height=c.height};
    gfx_Command ops[20];
    uint32_t data[16]={0};
    unsigned n=pond_plan(ops,20,data,16,0,scale,0,0,1,0);
    CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,3,NULL) && ctx.live==12);
    const unsigned states[][5]={{1,0,0x120101,3,0},{2,0,0,3,0},{2,0,0x120101,1,0},
      {2,0,0x120201,4,0},{2,0,0x340101,4,1},{1,1,0x120101,3,0},{2,1,0,3,0},{1,0,0x120101,3,0}};
    for(unsigned i=0;i<8;i++) {
      const unsigned *p=states[i];
      n=pond_plan(ops,20,data,16,p[0],scale,p[1],p[2],p[3],p[4]);
      CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,3,c.view));
      save(c,c.texture,i,"rgba");
      if(i==0 || i==5) {
        save(c,gfx_color_source(&ctx,1),i,"source");
        save(c,gfx_color_source(&ctx,3),i,"ids");
      }
      if(i==0) {
        n=pond_plan(ops,20,data,16,2,scale,0,0x120101,3,0);
        for(int j=0;j<11;j++) {
          uint64_t t=monotonic_ns();
          CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,3,c.view));
          wgpuDevicePoll(c.device,true,NULL);
          if(j) printf("pond %u %.3f ms\n",scale,(monotonic_ns()-t)*1e-6);
        }
      }
    }
    n=pond_plan(ops,20,data,16,3,scale,0,0,1,0);
    CHECK(n && gfx_issue(&ctx,ops,n,NULL,0,code,3,NULL) && !ctx.live);
    gfx_commands_close(&ctx);
  }
  capture_close(c);
}
