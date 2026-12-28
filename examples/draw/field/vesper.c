#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"

static const char step[]={
#embed "particle_step.wgsl"
},scene[]={
#embed "ridge.wgsl"
},sprites[]={
#embed "particle_soft.wgsl"
},display[]={
#embed "shadow.wgsl" suffix(,)
#embed "encode.wgsl"
};
static const WGPUStringView code[]={{step,sizeof step},{scene,sizeof scene},
    {sprites,sizeof sprites},{display,sizeof display}};
static gfx_Command ops[40];
static uint32_t data[8216];
static uint8_t state[32768],image[640*384*4];
static Capture c;
static GfxCommands ctx;

static void submit(unsigned phase,unsigned x,unsigned reset,unsigned steps,unsigned mode) {
  unsigned n=vesper_plan(ops,40,data,8216,phase,x,reset,steps,mode);
  CHECK(n && gfx_issue(&ctx,ops,n,data,reset?sizeof data:96,code,4,phase==1?c.view:NULL));
}

static void save(unsigned i,const char *ext,const void *bytes,size_t count) {
  char path[64];
  snprintf(path,sizeof path,"vesper-%u.%s",i,ext);
  FILE *f=fopen(path,"wb");
  CHECK(f && fwrite(bytes,1,count,f)==count && !fclose(f));
}

int main(void) {
  c=capture_open(640,384);
  ctx=(GfxCommands){.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                    .stream=tile_validate,.width=c.width,.height=c.height};
  submit(0,320,0,0,0);
  CHECK(ctx.live==14);
  for(unsigned i=0;i<=24;i++) {
    submit(2,320,!i,i?1:0,0);
    CHECK(capture_buffer(c,gfx_buffer_source(&ctx,1),0,state,sizeof state,sizeof state));
    save(i,"bin",state,sizeof state);
  }
  const unsigned cases[][3]={{320,8,0},{320,8,1},{320,0,6},{320,15,0},
      {216,8,0},{320,0,2},{320,0,3},{320,0,4},{320,0,5},{320,24,0}};
  for(unsigned i=0;i<10;i++) {
    submit(1,cases[i][0],1,cases[i][1],cases[i][2]);
    CHECK(capture_rgba8(c,c.texture,image,sizeof image,sizeof image));
    save(i,"rgba",image,sizeof image);
    if(!i) {
      CHECK(capture_buffer(c,gfx_buffer_source(&ctx,1),0,state,sizeof state,sizeof state));
      save(25,"bin",state,sizeof state);
    }
  }
  for(unsigned j=0;j<17;j++) {
    submit(2,320,1,0,0);
    wgpuDevicePoll(c.device,true,NULL);
    uint64_t start=monotonic_ns();
    submit(2,320,0,8,0);
    wgpuDevicePoll(c.device,true,NULL);
    if(j) printf("vesper step %.3f us\n",(monotonic_ns()-start)*.001/8);
  }
  submit(3,320,0,0,0);
  CHECK(!ctx.live);
  gfx_commands_close(&ctx);
  capture_close(c);
}
