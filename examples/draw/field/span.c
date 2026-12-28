#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"

static const char scene[]={
#embed "city.wgsl" suffix(,)
#embed "span.wgsl"
},filter[]={
#embed "edge_aa.wgsl"
},display[]={
#embed "shadow.wgsl" suffix(,)
#embed "encode.wgsl"
};
static const WGPUStringView code[]={{scene,sizeof scene},{filter,sizeof filter},{display,sizeof display}};

int main(void) {
  Capture c=capture_open(640,384);
  WGPULimits l=WGPU_LIMITS_INIT;
  CHECK(wgpuDeviceGetLimits(c.device,&l)==WGPUStatus_Success);
  CHECK(l.maxTextureDimension2D>=640 && l.maxSampledTexturesPerShaderStage &&
        l.maxUniformBuffersPerShaderStage && l.maxColorAttachmentBytesPerSample>=8 &&
        l.maxBindingsPerBindGroup>=2);
  GfxCommands ctx={.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                   .stream=tile_validate,.width=640,.height=384};
  gfx_Command ops[16];
  uint32_t data[8]={0};
  unsigned n=span_plan(ops,16,data,8,0,0,1,100,3,50);
  CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,3,NULL) && ctx.live==11);
  const unsigned states[][5]={{1,0,100,3,50},{2,1,100,3,50},{2,1,0,3,50},{2,1,100,100,50},
                              {2,1,100,3,0},{2,1,100,3,100},{1,2,100,3,50}};
  for(unsigned chart=0;chart<2;chart++) {
    for(unsigned i=0;i<7;i++) {
      const unsigned *p=states[i];
      n=span_plan(ops,16,data,8,p[0],chart,p[1],p[2],p[3],p[4]);
      CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,3,c.view));
      static uint8_t image[640*384*4];
      CHECK(capture_rgba8(c,c.texture,image,sizeof image,sizeof image));
      char path[64];
      snprintf(path,sizeof path,"span-%u-%u.rgba",chart,i);
      FILE *f=fopen(path,"wb");
      CHECK(f && fwrite(image,1,sizeof image,f)==sizeof image && !fclose(f));
      if (!chart && i<2) {
        n=span_plan(ops,16,data,8,2,chart,p[1],p[2],p[3],p[4]);
        for(int j=0;j<11;j++) {
          uint64_t t=monotonic_ns();
          CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,3,c.view));
          wgpuDevicePoll(c.device,true,NULL);
          if(j) printf("span %u %.3f ms\n",i,(monotonic_ns()-t)*1e-6);
        }
      }
    }
  }
  n=span_plan(ops,16,data,8,3,0,0,0,0,0);
  CHECK(n && gfx_issue(&ctx,ops,n,NULL,0,code,3,NULL) && !ctx.live);
  gfx_commands_close(&ctx);
  capture_close(c);
}
