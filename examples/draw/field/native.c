#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"

static bool issue(GfxCommands *ctx,Capture c,unsigned phase,unsigned gen,unsigned x,unsigned y) {
  static const char cs[]={
#embed "field.wgsl"
  };
  static const char fs[]={
#embed "palette.wgsl"
  };
  WGPUStringView shaders[]={{cs,sizeof cs},{fs,sizeof fs}};
  gfx_Command ops[9];
  uint32_t data[4];
  unsigned n=field_plan(ops,9,data,4,phase,gen,x,y);
  return n && gfx_issue(ctx,ops,n,data,sizeof data,shaders,2,phase==1?c.view:NULL);
}

static void frame(GfxCommands *ctx,Capture c,unsigned gen,unsigned x,unsigned y,const char *name) {
  CHECK(issue(ctx,c,1,gen,x,y));
  const unsigned char *pixels=capture_read(c,wgpuDeviceCreateCommandEncoder(c.device,NULL));
  FILE *file=fopen(name,"wb");
  CHECK(file && fwrite(pixels,4,640*384,file)==640*384 && !fclose(file));
  wgpuBufferUnmap(c.readback);
}

int main(void) {
  Capture c=capture_open(640,384);
  GfxCommands ctx={.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,.validate=field_validate};
  for (unsigned g=0;g<3;g++) {
    CHECK(issue(&ctx,c,0,g,0,0) && ctx.live==8);
    CHECK(!issue(&ctx,c,3,g,0,0));
    CHECK(!issue(&ctx,c,0,g,0,0));
    if (g) CHECK(!issue(&ctx,c,1,g-1,140,100));
    if (!g) frame(&ctx,c,g,140,100,"first.rgba");
    frame(&ctx,c,g,240,250,g==0?"moved.rgba":g==1?"rebuilt.rgba":"again.rgba");
    CHECK(issue(&ctx,c,2,g,0,0) && !ctx.live);
    CHECK(!issue(&ctx,c,2,g,0,0));
  }
  gfx_commands_close(&ctx);
  gfx_commands_close(&ctx);
  capture_close(c);
}
