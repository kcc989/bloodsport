#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"
#include "aperture_shaders.h"
#include <stdatomic.h>

static atomic_int result;
static void reported(WGPUPopErrorScopeStatus status,WGPUErrorType type,WGPUStringView message,void *a,void *b) {
  if (type!=WGPUErrorType_NoError) fprintf(stderr,"Expected diagnostic %.*s\n",(int)message.length,message.data);
  atomic_store(&result,status==WGPUPopErrorScopeStatus_Success && type==WGPUErrorType_NoError?1:-1);
}
static void save(const char *name,unsigned i,const void *bytes,size_t n) {
  char path[64];
  snprintf(path,sizeof path,"dust-%u.%s",i,name);
  FILE *f=fopen(path,"wb");
  CHECK(f && fwrite(bytes,1,n,f)==n && !fclose(f));
}

static void run(Capture c,bool bc,bool timing) {
  GfxCommands ctx={.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                   .stream=tile_validate,.width=512,.height=320};
  gfx_Command ops[24];
  uint32_t data[2624]={0};
  CHECK(dust_seed(data,2624,73));
  unsigned n=dust_plan(ops,24,data,2624,0,0,0,0,0,0,bc);
  CHECK(n==20);
  atomic_store(&result,0);
  WGPUPopErrorScopeCallbackInfo cb={.mode=WGPUCallbackMode_AllowSpontaneous,.callback=reported};
  CHECK(gfx_issue_scoped(&ctx,ops,n,data,sizeof data,dust_code,4,NULL,cb));
  wgpuDevicePoll(c.device,true,NULL);
  CHECK(atomic_load(&result)==1 && ctx.live==16);
  WGPUBuffer resolve=NULL;
  if (timing) {
    WGPUQuerySetDescriptor q=WGPU_QUERY_SET_DESCRIPTOR_INIT;
    q.type=WGPUQueryType_Timestamp;
    q.count=6;
    ctx.timestamps=wgpuDeviceCreateQuerySet(c.device,&q);
    WGPUBufferDescriptor d=WGPU_BUFFER_DESCRIPTOR_INIT;
    d.size=48;
    d.usage=WGPUBufferUsage_QueryResolve|WGPUBufferUsage_CopySrc;
    resolve=wgpuDeviceCreateBuffer(c.device,&d);
    CHECK(resolve && ctx.timestamps);
  }
  const uint32_t frames[][5]={{256,160,124,0,2560},{120,96,124,0,2560},{120,96,124,1,2560},
                               {120,96,124,1,0},{256,160,640,1,2560},{256,160,640,1,769}};
  for (unsigned i=0;i<6;i++) {
    const uint32_t *a=frames[i];
    n=dust_plan(ops,24,data,2624,1,a[0],a[1],a[2],a[3],a[4],bc);
    CHECK(n==8);
    ops[5].args[5]=20;
    CHECK(!gfx_issue(&ctx,ops,n,data,32,dust_code,4,c.view));
    ops[5].args[5]=16;
    CHECK(gfx_issue(&ctx,ops,n,data,32,dust_code,4,c.view));
    uint32_t records[12];
    CHECK(capture_buffer(c,gfx_buffer_source(&ctx,4),0,records,12,12));
    CHECK(capture_buffer(c,gfx_buffer_source(&ctx,5),0,records+3,36,36));
    CHECK(records[0]==(a[4]+63)/64 && records[4]==records[8] && records[4]<=a[4]);
    static uint8_t pixels[6][512*320*4],current[512*320*4];
    CHECK(capture_rgba8(c,c.texture,current,sizeof current,sizeof current));
    if (!bc) {
      memcpy(pixels[i],current,sizeof current);
      save("rgba",i,current,sizeof current);
      save("args",i,records,sizeof records);
    } else CHECK(!memcmp(pixels[i],current,sizeof current));
  }
  if (timing) {
    double period=wgpuQueueGetTimestampPeriod(c.queue);
    CHECK(period>0);
    for (unsigned i=0;i<30;i++) {
      uint64_t start=monotonic_ns();
      n=dust_plan(ops,24,data,2624,1,256,160,124,i,2560,bc);
      uint64_t planned=monotonic_ns();
      CHECK(gfx_issue(&ctx,ops,n,data,32,dust_code,4,c.view) && ctx.used==6);
      uint64_t submitted=monotonic_ns();
      WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
      wgpuCommandEncoderResolveQuerySet(enc,ctx.timestamps,0,6,resolve,0);
      wgpuCommandEncoderCopyBufferToBuffer(enc,resolve,0,c.readback,0,48);
      const uint64_t *t=(const uint64_t *)capture_map(c,enc,48);
      CHECK(t);
      if (i>=5) {
        printf("ns %llu %llu",(unsigned long long)(planned-start),(unsigned long long)(submitted-planned));
        for (int j=0;j<6;j+=2) printf(" %.0f",t[j+1]>t[j]?(t[j+1]-t[j])*period:0);
        puts("");
      }
      wgpuBufferUnmap(c.readback);
    }
    wgpuBufferRelease(resolve);
    wgpuQuerySetRelease(ctx.timestamps);
    ctx.timestamps=NULL;
  }
  n=dust_plan(ops,24,data,2624,2,0,0,0,0,0,bc);
  CHECK(gfx_issue(&ctx,ops,n,NULL,0,dust_code,4,NULL) && !ctx.live);
  gfx_commands_close(&ctx);
}

int main(void) {
  Capture c=example_device_features(example_instance(),NULL,true,true);
  capture_resize(&c,512,320);
  dust_limits(c);
  bool bc=wgpuDeviceHasFeature(c.device,WGPUFeatureName_TextureCompressionBC);
  bool timing=wgpuDeviceHasFeature(c.device,WGPUFeatureName_TimestampQuery);
  printf("BC1 %d timestamps %d\n",bc,timing);
  run(c,false,timing);
  if (bc) run(c,true,false);
  // Exercise the error scope with a module missing the requested entry point.
  GfxCommands bad={.device=c.device,.queue=c.queue,.stream=tile_validate};
  static const char wrong[]="@compute @workgroup_size(1) fn wrong_entry() {}";
  WGPUStringView source={wrong,sizeof wrong-1};
  gfx_Command invalid[]={{.code=4,.id=1},{.code=11}};
  WGPUPopErrorScopeCallbackInfo cb={.mode=WGPUCallbackMode_AllowSpontaneous,.callback=reported};
  atomic_store(&result,0);
  gfx_issue_scoped(&bad,invalid,2,NULL,0,&source,1,NULL,cb);
  wgpuDevicePoll(c.device,true,NULL);
  CHECK(atomic_load(&result)==-1);
  gfx_commands_close(&bad);
  capture_close(c);
}
