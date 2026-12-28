#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"

static const char scene[]={
#embed "beacon.wgsl"
},outline[]={
#embed "outline.wgsl"
},display[]={
#embed "shadow.wgsl" suffix(,)
#embed "encode.wgsl"
},inspect[]={
#embed "inspect_depth.wgsl"
};

static const WGPUStringView code[]={{scene,sizeof scene},{outline,sizeof outline},
    {display,sizeof display},{inspect,sizeof inspect}};

static void save(unsigned i,const char *ext,const void *bytes,size_t count) {
  char path[64];
  snprintf(path,sizeof path,"ink-%u.%s",i,ext);
  FILE *f=fopen(path,"wb");
  CHECK(f && fwrite(bytes,1,count,f)==count && !fclose(f));
}

int main(void) {
  Capture c=capture_open(640,384);
  WGPULimits l=WGPU_LIMITS_INIT;
  CHECK(wgpuDeviceGetLimits(c.device,&l)==WGPUStatus_Success);
  CHECK(l.maxTextureDimension2D>=640 && l.maxSampledTexturesPerShaderStage>=2 &&
        l.maxUniformBuffersPerShaderStage && l.maxColorAttachmentBytesPerSample>=8 &&
        l.maxBindingsPerBindGroup>=3 && l.maxStorageBufferBindingSize>=3932160);
  GfxCommands ctx={.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                   .stream=tile_validate,.width=640,.height=384};
  gfx_Command ops[24];
  uint32_t data[1040]={0};
  unsigned n=ink_plan(ops,24,data,1040,0,32,2,1,1);
  CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,4,NULL) && ctx.live==15);
  printf("ink boxes %u\n",data[3]);
  const unsigned states[][4]={{1,32,2,1},{2,32,2,0},{2,32,1,1},{2,32,4,1},{2,32,4,2},
                              {1,65,4,2},{1,32,2,1},{2,32,2,3}};
  for (unsigned i=0;i<8;i++) {
    const unsigned *p=states[i];
    n=ink_plan(ops,24,data,1040,p[0],p[1],p[2],p[3],1);
    CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,4,c.view));
    static uint8_t image[640*384*4],source[640*384*16];
    CHECK(capture_rgba8(c,c.texture,image,sizeof image,sizeof image));
    save(i,"rgba",image,sizeof image);
    if (i==0 || i==5) {
      n=ink_plan(ops,24,data,1040,3,p[1],p[2],p[3],1);
      CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,4,NULL));
      CHECK(capture_buffer(c,gfx_buffer_source(&ctx,13),0,source,sizeof source,sizeof source));
      save(i,"input",source,sizeof source);
    }
    if (i<=3) {
      n=ink_plan(ops,24,data,1040,2,p[1],p[2],p[3],1);
      for(int j=0;j<11;j++) {
        uint64_t t=monotonic_ns();
        CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,code,4,c.view));
        wgpuDevicePoll(c.device,true,NULL);
        if(j) printf("ink %u %.3f ms\n",i,(monotonic_ns()-t)*1e-6);
      }
    }
  }
  n=ink_plan(ops,24,data,1040,4,32,2,1,1);
  CHECK(n && gfx_issue(&ctx,ops,n,NULL,0,code,4,NULL) && !ctx.live);
  gfx_commands_close(&ctx);
  capture_close(c);
}
