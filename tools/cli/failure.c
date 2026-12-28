// Draw the complete binding-4 record produced by the replayed native app.
#define _POSIX_C_SOURCE 200809L
#include "triangle.h"
#include "capture.h"

int main(int argc, char **argv) {
    CHECK(argc == 3);
    unsigned w = strtoul(argv[1], NULL, 10), h = strtoul(argv[2], NULL, 10);
    CHECK(w && h && w <= 2048 && h <= 2048 && w % 64 == 0);
    unsigned char record[64];
    CHECK(fread(record, 1, sizeof record, stdin) == sizeof record);
    Capture c = capture_open(w, h);
    TrianglePass pass = triangle_open(c.device, WGPUTextureFormat_RGBA8Unorm);
    uint64_t start = monotonic_ns();
    WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(c.device, NULL);
    CHECK(triangle_encode(&pass, c.queue, enc, c.view, w, h, record, sizeof record));
    uint64_t encoded = monotonic_ns();
    const unsigned char *pixels = capture_read(c, enc);
    uint64_t finish = monotonic_ns();
    CHECK(pixels);
    printf("%llu %llu\n", (unsigned long long)(encoded-start), (unsigned long long)(finish-encoded));
    FILE *f = fopen("failure.rgba", "wb");
    CHECK(f && fwrite(pixels, 4, w*h, f) == w*h && !fclose(f));
    wgpuBufferUnmap(c.readback);
    triangle_close(&pass);
    capture_close(c);
}
