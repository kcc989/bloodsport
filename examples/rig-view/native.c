// Deterministic input and optional completion timing for the shared rig ABI.
#define _POSIX_C_SOURCE 200809L
#include "robot.h"

int main(int argc, char **argv) {
  bool bench = argc == 2 && !strcmp(argv[1], "--bench");
  CHECK(argc == 1 || bench);
  load_robot();
  gfx_LitView constants;
  CHECK(!rig_frame(bind_rows, nv, poses, 120*nj, vertices, nv+3, &constants, 1, 0, 1, W, H, 0, 1));
  CHECK(!blood_last_trap_code());
  Capture c = capture_open(W, H);
  LitPass pass = lit_open(c.device, c.queue, WGPUTextureFormat_RGBA8Unorm,
                          W, H, indices, ni, 6, nv, MaxInstances, 4);
  CHECK(pass.surface);
  const unsigned batches[] = {1,10,50};
  const unsigned ticks[] = {0,30,90,90};
  for (unsigned b=0; b<3; b++) {
    unsigned n = batches[b];
    for (unsigned step=0; step<(bench ? 110 : 4); ++step) {
      unsigned tick = bench ? step : ticks[step];
      uint64_t start = monotonic_ns();
      size_t len = n*nv+4;
      CHECK(rig_frame(bind_rows, nv, poses, 120*nj, vertices, len, &constants, 1,
                      tick, n, W, H, 0, bench || step!=3));
      uint64_t skin = monotonic_ns();
      WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(c.device, NULL);
      CHECK(lit_encode(&pass, c.queue, enc, c.view, &constants, sizeof constants,
                       vertices, len*sizeof(*vertices)));
      if (bench) {
        WGPUCommandBuffer cmd = wgpuCommandEncoderFinish(enc, NULL);
        wgpuQueueSubmit(c.queue, 1, &cmd);
        wgpuCommandBufferRelease(cmd);
        wgpuCommandEncoderRelease(enc);
        uint64_t submitted = monotonic_ns();
        wgpuDevicePoll(c.device, true, NULL);
        uint64_t done = monotonic_ns();
        if (step >= 10) printf("ns %u %llu %llu %llu\n", n, (unsigned long long)(skin-start),
            (unsigned long long)(submitted-skin), (unsigned long long)(done-start));
      } else {
        const unsigned char *pixels = capture_read(c, enc);
        char path[64];
        snprintf(path, sizeof path, "rig-%u-%u.rgba", n, step);
        FILE *image = fopen(path, "wb");
        CHECK(image && fwrite(pixels, 1, W*H*4, image) == W*H*4 && fclose(image) == 0);
        wgpuBufferUnmap(c.readback);
      }
    }
  }
  lit_close(&pass);
  lit_close(&pass);
  capture_close(c);
}
