#define _POSIX_C_SOURCE 200809L
#include "stride.h"
#include "commands.h"
#include "capture.h"

static const char scene[]={
#embed "sky.wgsl" suffix(,)
#embed "poster.wgsl"
},background[]={
#embed "sky.wgsl" suffix(,)
#embed "static.wgsl"
},resolve[]={
#embed "temporal.wgsl"
},display[]={
#embed "shadow.wgsl" suffix(,)
#embed "encode.wgsl"
},color[]={
#embed "metal.wgsl"
},motion[]={
#embed "motion.wgsl"
},skin[]={
#embed "motion_skin.wgsl"
},debug[]={
#embed "vectors.wgsl"
};
#define SOURCE(s) {s,sizeof s}
static const WGPUStringView code[]={SOURCE(scene),SOURCE(background),SOURCE(resolve),
    SOURCE(display),SOURCE(color),SOURCE(motion),SOURCE(debug),SOURCE(skin)};
static uint32_t data[57036];
static gfx_Command ops[40];
static float rows[984];
static uint8_t image[640*384*4],reference[sizeof image];

static void save(const char *name,const void *src,size_t bytes) {
  FILE *f=fopen(name,"wb");
  CHECK(f && fwrite(src,1,bytes,f)==bytes && !fclose(f));
}

// Isolate the device-local copy and dispatch using the accepted frame's
// commands. Keep them out of wall timing and run after capturing the image.
static void profile(Capture c,GfxCommands *ctx,unsigned n) {
  unsigned first=0;
  while(first<n && ops[first].code!=8) first++;
  CHECK(first+1<n && ops[first+1].code==19);
  for(unsigned count=1;count<=2;count++) {
    gfx_Command batch[65];
    for(unsigned i=0;i<32;i++) memcpy(batch+i*count,ops+first+2-count,count*sizeof *ops);
    batch[32*count]=(gfx_Command){.code=11};
    uint64_t start=monotonic_ns();
    CHECK(gfx_issue(ctx,batch,32*count+1,NULL,0,code,8,NULL));
    wgpuDevicePoll(c.device,true,NULL);
    printf("batch %u %.3f us\n",count,(monotonic_ns()-start)*1e-3/32);
  }
}

int main(int argc,char **argv) {
  const unsigned gpu=argc==2 && !strcmp(argv[1],"--gpu");
  const char *name=gpu?"palette":"stride";
  const unsigned words=gpu?57036:22356;
  static uint8_t glb[400000];
  FILE *f=fopen("web/knight.glb","rb");
  CHECK(f);
  size_t bytes=fread(glb,1,sizeof glb,f);
  CHECK(bytes && feof(f) && !fclose(f));
  uint64_t key=stride_open(glb,bytes);
  CHECK(key);
  for(unsigned generation=1;generation<=2;generation++) {
    Capture c=capture_open(640,384);
    GfxCommands ctx={.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                     .stream=stride_validate,.width=c.width,.height=c.height};
    unsigned n=stride_plan(key,ops,40,data,words,NULL,0,0,0,0,generation,0,0,0,gpu);
    CHECK(n && gfx_issue(&ctx,ops,n,data,words*4,code,8,NULL) && ctx.live==(gpu?32:27));
    for(unsigned mode=generation==1?0:1;mode<(generation==1?5:2);mode++) {
      for(unsigned frame=generation==1?0:7;frame<(generation==1?16:8);frame++) {
        const unsigned prior=frame?frame-1:0;
        const unsigned old=generation==2?1:frame?generation:0;
        uint64_t t=monotonic_ns();
        n=stride_plan(key,ops,40,data,words,rows,984,1,frame,prior,generation,old,frame%2,mode,gpu);
        CHECK(n);
        uint64_t planned=monotonic_ns();
        CHECK(gfx_issue(&ctx,ops,n,data,gpu?4176:89424,code,8,c.view));
        wgpuDevicePoll(c.device,true,NULL);
        if(frame && generation==1) printf("%s %u %.3f %.3f\n",name,mode,(planned-t)*1e-6,(monotonic_ns()-t)*1e-6);
        CHECK(capture_rgba8(c,c.texture,image,sizeof image,sizeof image));
        if(generation==2) { CHECK(!memcmp(reference,image,sizeof image)); continue; }
        if(mode==0 && frame==7) memcpy(reference,image,sizeof image);
        char path[64];
        snprintf(path,sizeof path,"%s-%u-%u.rgba",name,mode,frame);
        save(path,image,sizeof image);
        if(mode==1 && gpu) {
          static float pairs[22296];
          CHECK(capture_buffer(c,ctx.objects[18].buffer,0,pairs,sizeof pairs,sizeof pairs));
          snprintf(path,sizeof path,"palette-pose-%u.bin",frame);
          save(path,pairs,sizeof pairs);
          if(frame) profile(c,&ctx,n);
        } else if(mode==1) {
          snprintf(path,sizeof path,"pose-%u.bin",frame);
          save(path,data+60,89184);
          snprintf(path,sizeof path,"rows-%u.bin",frame);
          save(path,rows,sizeof rows);
        }
      }
    }
    n=stride_plan(key,ops,40,data,words,NULL,0,2,0,0,generation,0,0,0,gpu);
    CHECK(n && gfx_issue(&ctx,ops,n,NULL,0,code,8,NULL) && !ctx.live);
    gfx_commands_close(&ctx);
    capture_close(c);
  }
  stride_close(key);
}
