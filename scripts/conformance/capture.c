// Read one caller-selected packet from stdin. The native host owns the pass.
#define _POSIX_C_SOURCE 200809L
#include "capture.h"
#include "triangle.h"

int main(void) {
    unsigned char packet[64];
    CHECK(fread(packet, 1, sizeof packet, stdin) == sizeof packet);
    Capture c = capture_open(640, 400);
    TrianglePass pass = triangle_open(c.device, WGPUTextureFormat_RGBA8Unorm);
    WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(c.device, NULL);
    CHECK(triangle_encode(&pass, c.queue, enc, c.view, 640, 400, packet, sizeof packet));
    const unsigned char *pixels = capture_read(c, enc);
    FILE *file = fopen("native.rgba", "wb");
    CHECK(pixels && file && fwrite(pixels, 1, 640*400*4, file) == 640*400*4);
    CHECK(fclose(file) == 0);
    wgpuBufferUnmap(c.readback);
    triangle_close(&pass);
    capture_close(c);
}
