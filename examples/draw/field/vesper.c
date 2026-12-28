#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"

static const char step[]={
#embed "particle_step.wgsl"
},project[]={
#embed "particle_project.wgsl"
},order[]={
#embed "particle_order.wgsl"
},orrery[]={
#embed "orrery.wgsl"
},scene[]={
#embed "ridge.wgsl"
},sprites[]={
#embed "particle_soft.wgsl"
},display[]={
#embed "shadow.wgsl" suffix(,)
#embed "encode.wgsl"
};
static WGPUStringView code[]={{step,sizeof step},{scene,sizeof scene},
    {sprites,sizeof sprites},{display,sizeof display},{project,sizeof project},{order,sizeof order}};
static gfx_Command ops[40];
static uint32_t data[80044];
static uint8_t state[320000],image[640*384*4];
static Capture c;
static GfxCommands ctx;

static void submit(unsigned phase,unsigned x,unsigned reset,unsigned steps,unsigned mode) {
  unsigned n=vesper_plan(ops,40,data,80044,phase,x,reset,steps,mode);
  CHECK(n && gfx_issue(&ctx,ops,n,data,reset?(mode>=14?sizeof data:32944):176,code,6,phase==1?c.view:NULL));
}

static void save(unsigned i,const char *ext,const void *bytes,size_t count) {
  char path[64];
  snprintf(path,sizeof path,"vesper-%u.%s",i,ext);
  FILE *f=fopen(path,"wb");
  CHECK(f && fwrite(bytes,1,count,f)==count && !fclose(f));
}

static void world_cases(void) {
  code[1]=(WGPUStringView){orrery,sizeof orrery};
  submit(0,320,0,0,7);
  CHECK(ctx.live==17);
  const unsigned cases[][3]={{320,8,7},{128,8,7},{512,8,7},{320,8,8},
      {320,8,9},{320,0,7},{320,15,7},{320,24,7}};
  for(unsigned i=0;i<8;i++) {
    unsigned steps=cases[i][1];
    unsigned reset=i==0 || i>=5;
    submit(1,cases[i][0],reset,reset?steps:0,cases[i][2]);
    CHECK(capture_rgba8(c,c.texture,image,sizeof image,sizeof image));
    save(30+i,"rgba",image,sizeof image);
    for(unsigned b=0;b<2;b++) {
      CHECK(capture_buffer(c,gfx_buffer_source(&ctx,b?12:1),0,state,32768,32768));
      save(30+i+b*10,"bin",state,32768);
    }
  }
  submit(2,320,1,8,7);
  wgpuDevicePoll(c.device,true,NULL);
  for(unsigned i=0;i<17;i++) {
    uint64_t start=monotonic_ns();
    submit(4,320+i,0,0,7);
    wgpuDevicePoll(c.device,true,NULL);
    if(i) printf("orrery projection %.3f us\n",(monotonic_ns()-start)*.001);
  }
  submit(3,320,0,0,7);
  CHECK(!ctx.live);
}

static void inspect_order(unsigned id,unsigned buffer,unsigned bytes) {
  CHECK(capture_buffer(c,gfx_buffer_source(&ctx,buffer),0,state,bytes,sizeof state));
  save(id,"bin",state,bytes);
}

static void order_cases(unsigned size) {
  unsigned mode=size==500?10:14,base=size==500?100:200;
  ctx=(GfxCommands){.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                    .stream=tile_validate,.width=c.width,.height=c.height};
  submit(0,320,0,0,mode);
  CHECK(ctx.live==23);
  const unsigned cases[][2]={{320,0},{320,1},{320,2},{320,3},{512,0},{512,2},{320,2},{320,2}};
  for(unsigned i=0;i<8;i++) {
    unsigned policy=cases[i][1];
    submit(1,cases[i][0],i==0 || i==7,i==0?8:i==7?24:0,mode+policy);
    CHECK(capture_rgba8(c,c.texture,image,sizeof image,sizeof image));
    save(base+i,"rgba",image,sizeof image);
    inspect_order(base+i,12,size*64);
    if(policy) {
      inspect_order(base+10+i,20,32+size*8);
      inspect_order(base+20+i,19,size*64);
    }
  }
  submit(1,320,1,8,mode);
  wgpuDevicePoll(c.device,true,NULL);
  for(unsigned variant=0;variant<5;variant++) {
    for(unsigned i=0;i<9;i++) {
      uint64_t start=monotonic_ns();
      if(variant<2) submit(5,320,0,0,mode+1+variant);
      else submit(1,320+i,0,0,mode+variant-2);
      wgpuDevicePoll(c.device,true,NULL);
      if(i) printf("order %u %u %.3f us\n",size,variant,(monotonic_ns()-start)*.001);
    }
  }
  submit(3,320,0,0,mode);
  CHECK(!ctx.live);
  gfx_commands_close(&ctx);
}

int main(void) {
  c=capture_open(640,384);
  ctx=(GfxCommands){.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                    .stream=tile_validate,.width=c.width,.height=c.height};
  submit(0,320,0,0,0);
  CHECK(ctx.live==14);
  for(unsigned i=0;i<=24;i++) {
    submit(2,320,!i,i?1:0,0);
    CHECK(capture_buffer(c,gfx_buffer_source(&ctx,1),0,state,32768,32768));
    save(i,"bin",state,32768);
  }
  const unsigned cases[][3]={{320,8,0},{320,8,1},{320,0,6},{320,15,0},
      {216,8,0},{320,0,2},{320,0,3},{320,0,4},{320,0,5},{320,24,0}};
  for(unsigned i=0;i<10;i++) {
    submit(1,cases[i][0],1,cases[i][1],cases[i][2]);
    CHECK(capture_rgba8(c,c.texture,image,sizeof image,sizeof image));
    save(i,"rgba",image,sizeof image);
    if(!i) {
      CHECK(capture_buffer(c,gfx_buffer_source(&ctx,1),0,state,32768,32768));
      save(25,"bin",state,32768);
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
  ctx=(GfxCommands){.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                    .stream=tile_validate,.width=c.width,.height=c.height};
  world_cases();
  gfx_commands_close(&ctx);
  order_cases(500);
  order_cases(5000);
  capture_close(c);
}
