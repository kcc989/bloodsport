#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"

static const char scene[]={
#embed "helios.wgsl"
},select_id[]={
#embed "selection.wgsl"
},step[]={
#embed "particle_step.wgsl"
},project[]={
#embed "particle_project.wgsl"
},order[]={
#embed "particle_order.wgsl"
},soft[]={
#embed "particle_soft.wgsl"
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
},meter[]={
#embed "meter.wgsl"
};
#define SOURCE(name) {name,sizeof name}
static const WGPUStringView code[]={SOURCE(scene),SOURCE(select_id),SOURCE(step),SOURCE(project),
    SOURCE(order),SOURCE(soft),SOURCE(extract),SOURCE(reduce),SOURCE(expand),SOURCE(grade),SOURCE(meter)};
static gfx_Command ops[80];
static uint32_t data[8256];
static uint8_t bytes[3932160];
static Capture c;
static GfxCommands ctx;

static void save(unsigned i,const char *ext,unsigned size) {
  char file[64];
  snprintf(file,sizeof file,"helios-%u.%s",i,ext);
  FILE *f=fopen(file,"wb");
  CHECK(f && fwrite(bytes,1,size,f)==size && !fclose(f));
}
static void submit(unsigned phase,unsigned reset,unsigned steps,unsigned selected,unsigned light,unsigned gain,unsigned mode) {
  unsigned n=helios_plan(ops,80,data,8256,phase,reset,steps,selected,light,gain,mode);
  CHECK(n && gfx_issue(&ctx,ops,n,data,reset?sizeof data:256,code,11,(phase==1 || phase>=4)?c.view:NULL));
}
int main(void) {
  c=capture_open(640,384);
  ctx=(GfxCommands){.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                    .stream=tile_validate,.width=c.width,.height=c.height};
  submit(0,1,0,0,0,0,0);
  CHECK(ctx.live==47);
  const unsigned cases[][5]={{8,2,100,65,2},{8,0,100,65,2},{8,1,100,65,2},
    {8,2,100,0,2},{8,2,0,65,2},{8,2,100,65,1},{8,2,100,65,0},
    {8,0,100,0,0},{15,2,100,65,2},{24,2,100,65,2}};
  for(unsigned i=0;i<10;i++) {
    const unsigned *p=cases[i];
    submit(1,1,p[0],p[1],p[2],p[3],p[4]);
    CHECK(capture_rgba8(c,c.texture,bytes,983040,sizeof bytes));
    save(i,"rgba",983040);
    if(!i) {
      CHECK(capture_rgba8(c,gfx_color_source(&ctx,3),bytes,983040,sizeof bytes));
      save(0,"ids",983040);
    }
    if(p[4]==2) {
      CHECK(capture_buffer(c,gfx_buffer_source(&ctx,14),0,bytes,2032,sizeof bytes));
      save(i,"args",2032);
    }
    submit(2,0,0,0,0,0,0);
    CHECK(capture_buffer(c,gfx_buffer_source(&ctx,46),0,bytes,sizeof bytes,sizeof bytes));
    save(i,"pairs",sizeof bytes);
  }
  // Replay the same cases through retained passes. No readback in the timer.
  for(unsigned i=0;i<10;i++) {
    const unsigned *p=cases[i];
    unsigned phase=(i==0 || i==4 || i==5)?1:4;
    submit(phase,1,p[0],p[1],p[2],p[3],p[4]);
    CHECK(capture_rgba8(c,c.texture,bytes,983040,sizeof bytes));
    save(i,"reuse",983040);
    if(i==0) {
      submit(5,0,0,2,100,0,2);
      CHECK(capture_rgba8(c,c.texture,bytes,983040,sizeof bytes));
      save(3,"grade",983040);
    }
  }
  for(unsigned i=0;i<13;i++) {
    // Alternating order, identical projected poses for both measured variants.
    for(unsigned j=0;j<2;j++) {
      unsigned phase=((i+j)%2)?4:1;
      submit(1,1,i+2,2,100,65,2);
      wgpuDevicePoll(c.device,true,NULL);
      uint64_t start=monotonic_ns();
      submit(phase,0,1,2,100,65,2);
      wgpuDevicePoll(c.device,true,NULL);
      if(i) printf("helios phase %u %.3f ms\n",phase,(monotonic_ns()-start)*.000001);
    }
    uint64_t start=monotonic_ns();
    submit(5,0,0,2,100,i*10,2);
    wgpuDevicePoll(c.device,true,NULL);
    if(i) printf("helios phase 5 %.3f ms\n",(monotonic_ns()-start)*.000001);
  }
  submit(3,1,0,0,0,0,0);
  CHECK(!ctx.live);
  gfx_commands_close(&ctx);
  capture_close(c);
}
