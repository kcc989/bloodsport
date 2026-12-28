#define _POSIX_C_SOURCE 200809L
#include "trace.h"
#include "capture.h"
#include "commands.h"

static const char scene[]={
#embed "scene.wgsl"
}, outline[]={
#embed "outline.wgsl"
}, display[]={
#embed "shadow.wgsl" suffix(,)
#embed "display.wgsl"
};
static const WGPUStringView shaders[]={{scene,sizeof scene},{outline,sizeof outline},{display,sizeof display}};
static uint8_t glb[2<<20], atlas[4194304], image[512*768*4];
static uint32_t model[725916], frame[20];
static float rows[1440], pcm[9600];

static size_t load(const char *path, void *dst, size_t capacity) {
    FILE *f=fopen(path,"rb");
    CHECK(f);
    size_t n=fread(dst,1,capacity,f);
    CHECK(n && fgetc(f)==EOF && !fclose(f));
    return n;
}
static void save(const char *path, const void *data, size_t n) {
    FILE *f=fopen(path,"wb");
    CHECK(f && fwrite(data,1,n,f)==n && !fclose(f));
}

int main(void) {
    size_t bytes=load("web/knight.glb",glb,sizeof glb);
    CHECK(load("web/knight.rgba",atlas,sizeof atlas)==sizeof atlas);
    uint64_t start=monotonic_ns();
    CHECK(studio_model(glb,bytes,atlas,sizeof atlas,model,725916)==725916);
    printf("prepare_ns %llu\n",(unsigned long long)(monotonic_ns()-start));
    uint8_t keys[120]={0};
    CHECK(studio_motion(keys,120,rows,1440,pcm,9600)==1);
    for (unsigned i=0;i<9600;i++) CHECK(pcm[i]==0);
    keys[12]=1;
    start=monotonic_ns();
    unsigned event=studio_motion(keys,120,rows,1440,pcm,9600);
    CHECK(event>13 && event<120);
    printf("timeline_ns %llu\nlanding %u\n",(unsigned long long)(monotonic_ns()-start),event-1);
    save("motion.bin",rows,sizeof rows);
    save("impact.f32",pcm,sizeof pcm);

    Capture c=capture_open(768,512);
    GfxCommands ctx={.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                     .stream=studio_validate,.width=768,.height=512};
    gfx_Command ops[14];
    unsigned n=studio_open(ops,14);
    CHECK(n && gfx_issue(&ctx,ops,n,model,sizeof model,shaders,3,NULL) && ctx.live==12);
    CHECK(!studio_draw(ops,14,frame,20,rows,1440,120,2,100));
    const unsigned shots[][3]={{3,2,100},{28,2,100},{event-1,2,100},{92,2,100},{28,0,100},{28,2,225}};
    for (unsigned i=0;i<6;i++) {
        start=monotonic_ns();
        n=studio_draw(ops,14,frame,20,rows,1440,shots[i][0],shots[i][1],shots[i][2]);
        CHECK(n && gfx_issue(&ctx,ops,n,frame,sizeof frame,shaders,3,c.view) && ctx.live==12);
        wgpuDevicePoll(c.device,true,NULL);
        printf("draw_ns %llu\n",(unsigned long long)(monotonic_ns()-start));
        CHECK(capture_rgba8(c,c.texture,image,sizeof image,sizeof image));
        char file[32];
        snprintf(file,sizeof file,"frame-%u.rgba",i);
        save(file,image,sizeof image);
    }
    n=studio_close(ops,14);
    CHECK(n && gfx_issue(&ctx,ops,n,NULL,0,shaders,3,NULL) && !ctx.live);
    gfx_commands_close(&ctx);
    capture_close(c);
}
