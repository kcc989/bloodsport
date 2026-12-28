#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"
#include "silk_shaders.h"

static void save(unsigned frame,const char *ext,const void *bytes,size_t count) {
  char path[64];
  snprintf(path,sizeof path,"silk-%u.%s",frame,ext);
  FILE *f=fopen(path,"wb");
  CHECK(f && fwrite(bytes,1,count,f)==count && !fclose(f));
}

int main(void) {
  Capture c=capture_open(512,320);
  silk_limits(c);
  GfxCommands ctx={.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                   .stream=tile_validate,.width=512,.height=320};
  gfx_Command ops[32];
  uint32_t data[2064]={0};
  unsigned n=silk_plan(ops,32,data,2064,0,0,0,0,0);
  CHECK(n==26 && gfx_issue(&ctx,ops,n,data,sizeof data,silk_code,4,NULL) && ctx.live==22);
  const unsigned states[][4]={{1100,256,280,15},{1100,256,280,13},{1100,256,280,12},
    {1100,256,280,8},{1100,256,280,0},{1100,256,280,15},{1720,80,220,15},{0,80,220,15}};
  for (unsigned i=0;i<8;i++) {
    const unsigned *p=states[i];
    n=silk_plan(ops,32,data,2064,1,p[0],p[1],p[2],p[3]);
    CHECK(n && gfx_issue(&ctx,ops,n,data,sizeof data,silk_code,4,c.view) && ctx.live==22);
    uint32_t args[4],stream[2048];
    CHECK(capture_buffer(c,gfx_buffer_source(&ctx,12),0,args,16,16));
    CHECK(args[0]==6 && args[1]<=data[3] && data[3]<=128 && !args[2] && !args[3]);
    if (args[1]) CHECK(capture_buffer(c,gfx_buffer_source(&ctx,11),0,stream,64*args[1],8192));
    unsigned j=0;
    for (unsigned k=0;k<args[1];k++) {
      while (j<data[3] && memcmp(data+4+j*16,stream+k*16,64)) j++;
      CHECK(j<data[3]);
      j++;
    }
    static uint8_t image[512*320*4],first[sizeof image];
    CHECK(capture_rgba8(c,c.texture,image,sizeof image,sizeof image));
    if (i==0) memcpy(first,image,sizeof first);
    if (i==5) CHECK(!memcmp(first,image,sizeof first));
    save(i,"rgba",image,sizeof image);
    save(i,"input",data,16+64*data[3]);
    save(i,"records",stream,64*args[1]);
    printf("silk %u sampled %u visible %u\n",i,data[3],args[1]);
  }
  n=silk_plan(ops,32,data,2064,2,0,0,0,0);
  CHECK(gfx_issue(&ctx,ops,n,NULL,0,silk_code,4,NULL) && !ctx.live);
  gfx_commands_close(&ctx);
  capture_close(c);
}
