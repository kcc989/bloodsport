// Offscreen Linux smoke test. Only this readback fixture waits for the GPU.
#define _POSIX_C_SOURCE 200809L
#include <time.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "draw.h"
#include "triangle.h"
#include "compute_instance.h"

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "Failed: %s\n", #x); exit(1); } } while (0)
enum { Width = 640, Height = 400, Pitch = Width * 4, Size = Height * Pitch };

static void adapter_ready(WGPURequestAdapterStatus status, WGPUAdapter a,
                          WGPUStringView msg, void *out, void *unused) {
  if (status != WGPURequestAdapterStatus_Success)
    fprintf(stderr, "%.*s\n", (int)msg.length, msg.data);
  *(WGPUAdapter *)out = a;
}

static void device_ready(WGPURequestDeviceStatus status, WGPUDevice d,
                         WGPUStringView msg, void *out, void *unused) {
  if (status != WGPURequestDeviceStatus_Success)
    fprintf(stderr, "%.*s\n", (int)msg.length, msg.data);
  *(WGPUDevice *)out = d;
}

static void mapped(WGPUMapAsyncStatus status, WGPUStringView msg, void *out, void *unused) {
  *(bool *)out = status == WGPUMapAsyncStatus_Success;
}

static uint64_t monotonic_ns(void) {
  struct timespec t;
  CHECK(clock_gettime(CLOCK_MONOTONIC, &t) == 0);
  return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

int main(int argc, char **argv) {
  bool stream = argc == 2 && !strcmp(argv[1], "--stream");
  CHECK(argc == 1 || stream);
  WGPUInstanceDescriptor desc;
  WGPUInstanceExtras extras;
  bs_configure_compute_instance(&desc, &extras, getenv("BS_ALLOW_NONCOMPLIANT"));
  WGPUInstance instance = wgpuCreateInstance(&desc);
  CHECK(instance);
  // wgpu-native 29 resolves adapter and device requests synchronously.
  WGPUAdapter adapter = NULL;
  wgpuInstanceRequestAdapter(instance, NULL, (WGPURequestAdapterCallbackInfo){
    .mode = WGPUCallbackMode_AllowSpontaneous, .callback = adapter_ready, .userdata1 = &adapter});
  CHECK(adapter);
  WGPUAdapterInfo info = WGPU_ADAPTER_INFO_INIT;
  CHECK(wgpuAdapterGetInfo(adapter, &info) == WGPUStatus_Success);
  printf("Adapter %.*s\n", (int)info.device.length, info.device.data);
  printf("Type %s\n", info.adapterType == WGPUAdapterType_CPU ? "cpu" :
         info.adapterType == WGPUAdapterType_DiscreteGPU ? "discrete" :
         info.adapterType == WGPUAdapterType_IntegratedGPU ? "integrated" : "unknown");
  wgpuAdapterInfoFreeMembers(info);
  WGPUDevice device = NULL;
  wgpuAdapterRequestDevice(adapter, NULL, (WGPURequestDeviceCallbackInfo){
    .mode = WGPUCallbackMode_AllowSpontaneous, .callback = device_ready, .userdata1 = &device});
  CHECK(device);
  WGPUQueue queue = wgpuDeviceGetQueue(device);
  WGPUTextureDescriptor td = WGPU_TEXTURE_DESCRIPTOR_INIT;
  td.size = (WGPUExtent3D){Width, Height, 1};
  td.format = WGPUTextureFormat_RGBA8Unorm;
  td.usage = WGPUTextureUsage_RenderAttachment | WGPUTextureUsage_CopySrc;
  WGPUTexture texture = wgpuDeviceCreateTexture(device, &td);
  WGPUTextureView view = wgpuTextureCreateView(texture, NULL);
  WGPUBufferDescriptor bd = WGPU_BUFFER_DESCRIPTOR_INIT;
  bd.size = Size;
  bd.usage = WGPUBufferUsage_CopyDst | WGPUBufferUsage_MapRead;
  WGPUBuffer readback = wgpuDeviceCreateBuffer(device, &bd);
  TrianglePass pass = triangle_open(device, td.format);
  gfx_Triangle tri = {0};
  CHECK(draw_frame(&tri, 1, 0, Height, 0, 0) == 0 && !blood_last_trap_code());
  unsigned count = 2;
  if (stream) CHECK(scanf("%4u", &count) == 1 && count > 0 && count <= 256);
  for (unsigned i = 0; i < count; ++i) {
    unsigned x = i ? 160 : 320, y = 200;
    if (stream) CHECK(scanf("%4u%4u", &x, &y) == 2 && x < Width && y < Height);
    uint64_t start = monotonic_ns();
    CHECK(draw_frame(&tri, 1, Width, Height, x, y) == 1 && !blood_last_trap_code());
    WGPUCommandEncoder enc = wgpuDeviceCreateCommandEncoder(device, NULL);
    CHECK(triangle_encode(&pass, queue, enc, view, Width, Height, &tri, sizeof tri));
    WGPUTexelCopyTextureInfo src = WGPU_TEXEL_COPY_TEXTURE_INFO_INIT;
    src.texture = texture;
    WGPUTexelCopyBufferInfo dst = WGPU_TEXEL_COPY_BUFFER_INFO_INIT;
    dst.buffer = readback;
    dst.layout.bytesPerRow = Pitch;
    wgpuCommandEncoderCopyTextureToBuffer(enc, &src, &dst, &td.size);
    WGPUCommandBuffer commands = wgpuCommandEncoderFinish(enc, NULL);
    wgpuQueueSubmit(queue, 1, &commands);
    wgpuCommandBufferRelease(commands);
    wgpuCommandEncoderRelease(enc);
    bool ok = false;
    wgpuBufferMapAsync(readback, WGPUMapMode_Read, 0, Size, (WGPUBufferMapCallbackInfo){
      .mode = WGPUCallbackMode_AllowSpontaneous, .callback = mapped, .userdata1 = &ok});
    wgpuDevicePoll(device, true, NULL);
    CHECK(ok);
    const unsigned char *pixels = wgpuBufferGetConstMappedRange(readback, 0, Size);
    uint64_t elapsed = monotonic_ns() - start;
    CHECK(pixels && pixels[y * Pitch + x * 4 + 1] > 100);
    if (!stream) CHECK(!memcmp(pixels, pixels + 200 * Pitch + (480 - x) * 4, 4));
    char name[32];
    snprintf(name, sizeof name, "%04u.rgba", i);
    FILE *file = fopen(stream ? name : (i ? "moved.rgba" : "center.rgba"), "wb");
    CHECK(file && fwrite(pixels, 1, Size, file) == Size && fclose(file) == 0);
    wgpuBufferUnmap(readback);
    if (stream) printf("Frame %u %u %u %llu\n", i, x, y, (unsigned long long)elapsed);
  }
  triangle_close(&pass);
  triangle_close(&pass);
  wgpuBufferRelease(readback);
  wgpuTextureViewRelease(view);
  wgpuTextureRelease(texture);
  wgpuQueueRelease(queue);
  wgpuDeviceRelease(device);
  wgpuAdapterRelease(adapter);
  wgpuInstanceRelease(instance);
  if (!stream) puts("Two frames verified");
}
