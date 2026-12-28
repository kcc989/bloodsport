// Offscreen Linux smoke test. Only this readback fixture waits for the GPU.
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

int main(void) {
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
  for (int i = 0; i < 2; ++i) {
    int x = i ? 160 : 320;
    CHECK(draw_frame(&tri, 1, Width, Height, x, 200) == 1 && !blood_last_trap_code());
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
    CHECK(pixels && pixels[200 * Pitch + x * 4 + 1] > 100);
    CHECK(!memcmp(pixels, pixels + 200 * Pitch + (480 - x) * 4, 4));
    FILE *file = fopen(i ? "moved.rgba" : "center.rgba", "wb");
    CHECK(file && fwrite(pixels, 1, Size, file) == Size && fclose(file) == 0);
    wgpuBufferUnmap(readback);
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
  puts("Two frames verified");
}
