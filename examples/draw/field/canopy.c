#define _POSIX_C_SOURCE 200809L
#include "field.h"
#include "commands.h"
#include "capture.h"
#include "canopy_shaders.h"

static void check_scene(Capture c,unsigned depth,unsigned shape) {
  GfxCommands ctx={.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                   .stream=tile_validate,.width=512,.height=320};
  gfx_Command ops[40];
  uint32_t data[160]={0};
  CHECK(canopy_mesh(data,160,shape));
  unsigned n=canopy_plan(ops,40,data,160,0,0,0,0,depth);
  CHECK(n==34);
  ops[6].args[2]=0;
  CHECK(!gfx_issue(&ctx,ops,n,data,sizeof data,canopy_code,3,NULL) && !ctx.live);
  n=canopy_plan(ops,40,data,160,0,0,0,0,depth);
  CHECK(gfx_issue(&ctx,ops,n,data,sizeof data,canopy_code,3,NULL) && ctx.live==16);
  n=canopy_plan(ops,40,data,160,3,0,0,0,depth);
  CHECK(n==6 && !gfx_issue(&ctx,ops,n,data,16,canopy_code,3,c.view));
  const char *names[]={"hard","linear","wide","shifted"};
  for (unsigned i=0;i<4;i++) {
    static uint8_t pixels[512*320*4],stored[sizeof pixels],reference[4][sizeof pixels];
    for (unsigned split=0;split<=2;split++) {
      n=canopy_plan(ops,40,data,160,split==2?3:1,i>2?2:i,i>2?28:16,split,depth);
      CHECK(n==(split==2?6:split?38:10) && gfx_issue(&ctx,ops,n,data,16,canopy_code,3,c.view));
      CHECK(capture_rgba8(c,c.texture,pixels,sizeof pixels,sizeof pixels));
      CHECK(capture_rgba8(c,gfx_color_source(&ctx,9),stored,sizeof stored,sizeof stored));
      CHECK(!memcmp(pixels,stored,sizeof pixels));
      if (!depth && !shape && !split) {
        memcpy(reference[i],pixels,sizeof pixels);
        char path[80];
        snprintf(path,sizeof path,"canopy-%s.rgba",names[i]);
        FILE *f=fopen(path,"wb");
        CHECK(f && fwrite(pixels,1,sizeof pixels,f)==sizeof pixels && !fclose(f));
      }
      if (shape) CHECK(memcmp(reference[i],pixels,sizeof pixels));
      else CHECK(!memcmp(reference[i],pixels,sizeof pixels));
    }
  }
  n=canopy_plan(ops,40,data,160,2,0,0,0,depth);
  CHECK(gfx_issue(&ctx,ops,n,NULL,0,canopy_code,3,NULL) && !ctx.live);
  gfx_commands_close(&ctx);
}

int main(void) {
  Capture c=capture_open(512,320);
  canopy_limits(c);
  for (unsigned depth=0;depth<3;depth++) check_scene(c,depth,0);
  check_scene(c,0,1);
  capture_close(c);
}
