// Offscreen Linux smoke test. Only this readback fixture waits for the GPU.
#define _POSIX_C_SOURCE 200809L
#include "draw.h"
#include "triangle.h"
#include "capture.h"

enum { Width = 640, Height = 400, Pitch = Width * 4, Size = Height * Pitch };

int main(int argc, char **argv) {
  bool stream = argc == 2 && !strcmp(argv[1], "--stream");
  CHECK(argc == 1 || stream);
  Capture c = capture_open(Width, Height);
  TrianglePass pass = triangle_open(c.device, WGPUTextureFormat_RGBA8Unorm);
  gfx_Triangle tri = {0};
  CHECK(draw_frame(&tri, 1, 0, Height, 0, 0) == 0 && !blood_last_trap_code());
  unsigned count = 2;
  if (stream) CHECK(scanf("%4u", &count) == 1 && count > 0 && count <= 256);
  for (unsigned i = 0; i < count; ++i) {
    unsigned x = i ? 160 : 320, y = 200;
    if (stream) CHECK(scanf("%4u%4u", &x, &y) == 2 && x < Width && y < Height);
    uint64_t start = monotonic_ns();
    CHECK(draw_frame(&tri, 1, Width, Height, x, y) == 1 && !blood_last_trap_code());
    WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(c.device, NULL);
    CHECK(triangle_encode(&pass, c.queue, enc, c.view, Width, Height, &tri, sizeof tri));
    const unsigned char *pixels = capture_read(c, enc);
    uint64_t elapsed = monotonic_ns() - start;
    CHECK(pixels && pixels[y * Pitch + x * 4 + 1] > 100);
    if (!stream) CHECK(!memcmp(pixels, pixels + 200 * Pitch + (480 - x) * 4, 4));
    char name[32];
    snprintf(name, sizeof name, "%04u.rgba", i);
    FILE *file = fopen(stream ? name : (i ? "moved.rgba" : "center.rgba"), "wb");
    CHECK(file && fwrite(pixels, 1, Size, file) == Size && fclose(file) == 0);
    wgpuBufferUnmap(c.readback);
    if (stream) printf("Frame %u %u %u %llu\n", i, x, y, (unsigned long long)elapsed);
  }
  triangle_close(&pass);
  triangle_close(&pass);
  capture_close(c);
  if (!stream) puts("Two frames verified");
}
