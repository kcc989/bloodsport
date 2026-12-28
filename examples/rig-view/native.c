// Deterministic input and optional completion timing for the shared rig ABI.
#define _POSIX_C_SOURCE 200809L
#include "robot.h"

int main(int argc, char **argv) {
  bool bench = argc == 2 && !strcmp(argv[1], "--bench");
  bool stream = argc == 2 && !strcmp(argv[1], "--stream");
  CHECK(argc == 1 || bench || stream);
  load_rig();
  gfx_LitView constants;
  CHECK(!rig_frame(bind_rows, nv, poses, frames*nj, vertices, nv+3, &constants, 1, 0, 1, W, H, 0, 1));
  CHECK(!blood_last_trap_code());
  CHECK(prepare(&constants, 0, 50, W, H, 0, true, 12) && constants.instances == 0);
  CHECK(prepare(&constants, 0, 50, W, H, 0, true, 3) && constants.instances > 0 && constants.instances < 50);
  Capture c = capture_open(W, H);
  LitPass pass = pass_open(c, WGPUTextureFormat_RGBA8Unorm, W, H);
  CHECK(pass.surface);
  const unsigned batches[] = {1,10,50};
  const unsigned ticks[] = {0,30,90,90};
  unsigned samples = 0;
  if (stream) {
    WGPUAdapterInfo info = WGPU_ADAPTER_INFO_INIT;
    CHECK(wgpuAdapterGetInfo(c.adapter, &info) == WGPUStatus_Success);
    printf("Driver %.*s\n", (int)info.description.length, info.description.data ? info.description.data : "");
    wgpuAdapterInfoFreeMembers(info);
    CHECK(scanf("%4u", &samples) == 1 && samples > 0 && samples <= 256);
  }
  for (unsigned b=0; b<(stream ? 1 : 3); b++) {
    unsigned n = batches[b];
    for (unsigned step=0; step<(stream ? samples : bench ? 50 : 4); ++step) {
      unsigned tick = bench || stream ? step : ticks[step]*(frames/120);
      unsigned shadows = bench || step!=3;
      if (stream) {
        CHECK(scanf("%4u%4u%4u", &n, &tick, &shadows) == 3);
        CHECK((n == 1 || n == 10 || n == 50) && tick < frames && shadows <= 1);
      }
      uint64_t start = monotonic_ns();
      CHECK(prepare(&constants, tick, n, W, H, 0, shadows, 0));
      CHECK(constants.instances == n);
      uint64_t skin = monotonic_ns();
      WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(c.device, NULL);
      CHECK(encode(&pass, c, enc, c.view, &constants));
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
        char path[128];
        if (stream) {
          printf("Frame %u %llu\n", step, (unsigned long long)(monotonic_ns()-start));
          snprintf(path, sizeof path, "%04u.rgba", step);
        } else snprintf(path, sizeof path, "%s/rig-%u-%u.rgba", prefix, n, step);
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
