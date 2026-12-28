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
