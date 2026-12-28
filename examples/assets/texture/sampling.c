#define _POSIX_C_SOURCE 200809L
#include "reader.h"
#include "commands.h"
#include "capture.h"

// Only the trusted test harness supplies this seven-command plan.
void read_taps(const gfx_Command *ops, const void *data, uint32_t bytes,
               const char *shader, float *taps, uint32_t levels) {
    CHECK(levels >= 1 && levels <= 14);
    Capture c = capture_open(64,32);
    GfxCommands ctx = {.device=c.device,.queue=c.queue,.format=WGPUTextureFormat_RGBA8Unorm,
                       .validate=validate_mips};
    WGPUStringView code = {shader,strlen(shader)};
    CHECK(gfx_issue(&ctx,ops,7,data,bytes,&code,1,NULL));
    const uint32_t n = ops[0].args[0];
    CHECK(n == levels*80 || (levels == 8 && n == 8*128*128*4));
    CHECK(capture_buffer(c,gfx_buffer_source(&ctx,1),0,taps,n,n));
    gfx_commands_close(&ctx);
    capture_close(c);
}

// Keep the last successful readback live across rejected publications.
static Capture device;
static GfxCommands live;
int begin_colors(int request) {
    device = example_device_features(example_instance(),NULL,false,request);
    capture_resize(&device,64,32);
    return wgpuDeviceHasFeature(device.device,WGPUFeatureName_TextureCompressionBC);
}
void color_taps(const gfx_Command *ops,const void *data,uint32_t bytes,
                const char *shader,unsigned char *taps) {
    if (ops) {
        GfxCommands next = {.device=device.device,.queue=device.queue,
            .format=WGPUTextureFormat_RGBA8Unorm,.validate=validate_mips};
        WGPUStringView code = {shader,strlen(shader)};
        CHECK(gfx_issue(&next,ops,9,data,bytes,&code,1,NULL));
        CHECK(capture_rgba8(device,gfx_color_source(&next,1),taps,20,256));
        if (live.device) gfx_commands_close(&live);
        live = next;
    } else {
        CHECK(capture_rgba8(device,gfx_color_source(&live,1),taps,20,256));
    }
}
void end_colors(void) {
    gfx_commands_close(&live);
    live = (GfxCommands){0};
    capture_close(device);
}

void probe_taps(const gfx_Command *ops,const void *data,uint32_t bytes,
                const char *fragment,const char *compute,int mixed,float *taps,unsigned char *pixels) {
    GfxCommands next = {.device=device.device,.queue=device.queue,
        .format=WGPUTextureFormat_RGBA8Unorm,.validate=validate_mips};
    WGPUStringView code[] = {{fragment,strlen(fragment)},{compute,strlen(compute)}};
    CHECK(gfx_issue(&next,ops,mixed?13:10,data,bytes,code,2,NULL));
    CHECK(capture_buffer(device,gfx_buffer_source(&next,6),0,taps,80,80));
    if (mixed) CHECK(capture_rgba8(device,gfx_color_source(&next,1),pixels,20,256));
    gfx_commands_close(&next);
}

void draw_quad(const gfx_Command *ops,const void *data,uint32_t bytes,const char *shader,unsigned char *out) {
    GfxCommands next = {.device=device.device,.queue=device.queue,
        .format=WGPUTextureFormat_RGBA8Unorm,.validate=validate_mips};
    WGPUStringView code = {shader,strlen(shader)};
    CHECK(gfx_issue(&next,ops,11,data,bytes,&code,1,NULL));
    CHECK(capture_rgba8(device,gfx_color_source(&next,1),out,65536,65536));
    gfx_commands_close(&next);
}

void draw_frames(const gfx_Command *ops,const void *data,uint32_t bytes,const char *shader,unsigned char *out) {
    GfxCommands next = {.device=device.device,.queue=device.queue,
        .format=WGPUTextureFormat_RGBA8Unorm,.validate=validate_mips};
    WGPUStringView code = {shader,strlen(shader)};
    CHECK(gfx_issue(&next,ops,12,data,bytes,&code,1,NULL));
    CHECK(capture_rgba8(device,gfx_color_source(&next,1),out,384*384*4,384*384*4));
    gfx_commands_close(&next);
}

void draw_blend(const gfx_Command *ops,const void *data,uint32_t bytes,
                const char *solid,const char *over,unsigned char *out) {
    GfxCommands next = {.device=device.device,.queue=device.queue,
        .format=WGPUTextureFormat_RGBA8Unorm,.validate=validate_mips};
    WGPUStringView code[] = {{solid,strlen(solid)},{over,strlen(over)}};
    CHECK(gfx_issue(&next,ops,26,data,bytes,code,2,NULL));
    CHECK(capture_rgba8(device,gfx_color_source(&next,1),out,256*256*4,256*256*4));
    gfx_commands_close(&next);
}
