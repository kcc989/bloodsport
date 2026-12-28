// Shared by offscreen examples. Uses synchronous wgpu-native 29 initialization.
// Only the capture path blocks on mapping. This helper exits on GPU errors.
#pragma once
#include <webgpu/wgpu.h>
#include <time.h>
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "compute_instance.h"

#define CHECK(x) do { if (!(x)) { fprintf(stderr, "Failed: %s\n", #x); exit(1); } } while (0)

typedef struct {
  WGPUInstance instance;
  WGPUAdapter adapter;
  WGPUDevice device;
  WGPUQueue queue;
  WGPUTexture texture;
  WGPUTextureView view;
  WGPUBuffer readback;
  uint32_t width, height;
} Capture;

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

static inline uint64_t monotonic_ns(void) {
  struct timespec t;
  CHECK(clock_gettime(CLOCK_MONOTONIC, &t) == 0);
  return (uint64_t)t.tv_sec * 1000000000 + t.tv_nsec;
}

static WGPUInstance example_instance(void) {
  WGPUInstanceDescriptor desc;
  WGPUInstanceExtras extras;
  bs_configure_compute_instance(&desc, &extras, getenv("BS_ALLOW_NONCOMPLIANT"));
  WGPUInstance instance = wgpuCreateInstance(&desc);
  CHECK(instance);
  return instance;
}

static Capture example_device_features(WGPUInstance instance, WGPUSurface surface, bool timer, bool bc) {
  WGPURequestAdapterOptions options = WGPU_REQUEST_ADAPTER_OPTIONS_INIT;
  options.compatibleSurface = surface;
  // wgpu-native 29 resolves adapter and device requests synchronously.
  WGPUAdapter adapter = NULL;
  wgpuInstanceRequestAdapter(instance, &options, (WGPURequestAdapterCallbackInfo){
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
  WGPUDeviceDescriptor desc = WGPU_DEVICE_DESCRIPTOR_INIT;
  WGPUFeatureName features[2];
  if (timer && wgpuAdapterHasFeature(adapter,WGPUFeatureName_TimestampQuery))
    features[desc.requiredFeatureCount++]=WGPUFeatureName_TimestampQuery;
  if (bc && wgpuAdapterHasFeature(adapter,WGPUFeatureName_TextureCompressionBC))
    features[desc.requiredFeatureCount++]=WGPUFeatureName_TextureCompressionBC;
  if (desc.requiredFeatureCount) desc.requiredFeatures=features;
  wgpuAdapterRequestDevice(adapter, &desc, (WGPURequestDeviceCallbackInfo){
    .mode = WGPUCallbackMode_AllowSpontaneous, .callback = device_ready, .userdata1 = &device});
  CHECK(device);
  WGPUQueue queue = wgpuDeviceGetQueue(device);
  CHECK(queue);
  return (Capture){.instance=instance, .adapter=adapter, .device=device, .queue=queue};
}

static inline Capture example_device_options(WGPUInstance instance, WGPUSurface surface, bool timer) {
  return example_device_features(instance,surface,timer,false);
}

static inline Capture example_device(WGPUInstance instance, WGPUSurface surface) {
  return example_device_options(instance, surface, false);
}

// Replace only capture attachments. Caller must finish and unmap first.
static inline void capture_resize(Capture *owner, uint32_t width, uint32_t height) {
  CHECK(width && height);
  Capture c = *owner;
  if (c.width == width && c.height == height) return;
  WGPUDevice device = c.device;
  WGPUTextureDescriptor td = WGPU_TEXTURE_DESCRIPTOR_INIT;
  td.dimension=WGPUTextureDimension_2D;
  td.size = (WGPUExtent3D){width, height, 1};
  td.format = WGPUTextureFormat_RGBA8Unorm;
  td.usage = WGPUTextureUsage_RenderAttachment | WGPUTextureUsage_CopySrc;
  WGPUTexture texture = wgpuDeviceCreateTexture(device, &td);
  WGPUTextureView view = wgpuTextureCreateView(texture, NULL);
  WGPUBufferDescriptor bd = WGPU_BUFFER_DESCRIPTOR_INIT;
  bd.size = ((4ull * width + 255) & ~255ull) * height;
  bd.usage = WGPUBufferUsage_CopyDst | WGPUBufferUsage_MapRead;
  WGPUBuffer readback = wgpuDeviceCreateBuffer(device, &bd);
  CHECK(texture && view && readback);
  if (c.readback) wgpuBufferRelease(c.readback);
  if (c.view) wgpuTextureViewRelease(c.view);
  if (c.texture) wgpuTextureRelease(c.texture);
  c.texture = texture;
  c.view = view;
  c.readback = readback;
  c.width = width;
  c.height = height;
  *owner = c;
}

static inline Capture capture_open_options(uint32_t width, uint32_t height, bool timer) {
  Capture c = example_device_options(example_instance(), NULL, timer);
  capture_resize(&c,width,height);
  return c;
}

static inline Capture capture_open(uint32_t width, uint32_t height) {
  return capture_open_options(width, height, false);
}

static inline const unsigned char *capture_map(Capture c,WGPUCommandEncoder enc,size_t bytes) {
  WGPUBuffer readback=c.readback;
  WGPUQueue queue=c.queue;
  WGPUDevice device=c.device;
  WGPUCommandBuffer commands = wgpuCommandEncoderFinish(enc, NULL);
  wgpuQueueSubmit(queue, 1, &commands);
  wgpuCommandBufferRelease(commands);
  wgpuCommandEncoderRelease(enc);
  bool ok = false;
  wgpuBufferMapAsync(readback, WGPUMapMode_Read, 0, bytes, (WGPUBufferMapCallbackInfo){
    .mode = WGPUCallbackMode_AllowSpontaneous, .callback = mapped, .userdata1 = &ok});
  wgpuDevicePoll(device, true, NULL);
  if (!ok) return NULL;
  const unsigned char *pixels = wgpuBufferGetConstMappedRange(readback, 0, bytes);

  return pixels; // unmap before reuse
}

static inline bool capture_buffer(Capture c,WGPUBuffer src,uint64_t offset,void *dst,size_t bytes,size_t budget) {
  if (!src || !dst || !bytes || bytes>budget || (offset|bytes)%4 ||
      !(wgpuBufferGetUsage(src)&WGPUBufferUsage_CopySrc) || offset>wgpuBufferGetSize(src) ||
      bytes>wgpuBufferGetSize(src)-offset) return false;
  WGPUBufferDescriptor d=WGPU_BUFFER_DESCRIPTOR_INIT;
  d.usage=WGPUBufferUsage_CopyDst|WGPUBufferUsage_MapRead;
  d.size=bytes;
  c.readback=wgpuDeviceCreateBuffer(c.device,&d);
  if (!c.readback) return false;
  WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
  if (!enc) { wgpuBufferRelease(c.readback); return false; }
  wgpuCommandEncoderCopyBufferToBuffer(enc,src,offset,c.readback,0,bytes);
  const unsigned char *mapped_bytes=capture_map(c,enc,bytes);
  bool ok=mapped_bytes!=NULL;
  if (ok) {
    memcpy(dst,mapped_bytes,bytes);
    wgpuBufferUnmap(c.readback);
  }
  wgpuBufferRelease(c.readback);
  return ok;
}

static inline const unsigned char *capture_read_padded(Capture c, WGPUCommandEncoder enc, uint32_t pitch) {
  CHECK(pitch%256==0 && pitch>=4ull*c.width);
  WGPUTexture texture = c.texture;
  WGPUBuffer readback = c.readback;
  WGPUExtent3D size = {c.width, c.height, 1};
  size_t bytes = (size_t)pitch * c.height;
  CHECK(wgpuBufferGetSize(readback)>=bytes);
  WGPUTexelCopyTextureInfo src = WGPU_TEXEL_COPY_TEXTURE_INFO_INIT;
  src.texture = texture;
  WGPUTexelCopyBufferInfo dst = WGPU_TEXEL_COPY_BUFFER_INFO_INIT;
  dst.buffer = readback;
  dst.layout.bytesPerRow = pitch;
  wgpuCommandEncoderCopyTextureToBuffer(enc, &src, &dst, &size);
  const unsigned char *pixels=capture_map(c,enc,bytes);
  CHECK(pixels);
  return pixels;
}

// Rows use the WebGPU 256-byte stride alignment. For tight RGBA8 use capture_rgba8.
static inline const unsigned char *capture_read(Capture c, WGPUCommandEncoder enc) {
  return capture_read_padded(c,enc,(4*c.width+255u)&~255u);
}

static void capture_close(Capture c) {
  if (c.readback) wgpuBufferRelease(c.readback);
  if (c.view) wgpuTextureViewRelease(c.view);
  if (c.texture) wgpuTextureRelease(c.texture);
  wgpuQueueRelease(c.queue);
  wgpuDeviceRelease(c.device);
  wgpuAdapterRelease(c.adapter);
  wgpuInstanceRelease(c.instance);
}

// Explicit blocking readback. The caller owns both source and tight destination.
static inline bool capture_rgba8(Capture c,WGPUTexture source,void *dst,size_t length,size_t budget) {
  if (!source || !dst || wgpuTextureGetFormat(source)!=WGPUTextureFormat_RGBA8Unorm ||
      !(wgpuTextureGetUsage(source)&WGPUTextureUsage_CopySrc) ||
      wgpuTextureGetSampleCount(source)!=1 || wgpuTextureGetDimension(source)!=WGPUTextureDimension_2D)
    return false;
  c.width=wgpuTextureGetWidth(source);
  c.height=wgpuTextureGetHeight(source);
  uint32_t row=4*c.width,pitch=(row+255u)&~255u;
  if ((uint64_t)pitch*c.height>budget || (uint64_t)row*c.height>length) return false;
  WGPUBufferDescriptor d=WGPU_BUFFER_DESCRIPTOR_INIT;
  d.size=(uint64_t)pitch*c.height;
  d.usage=WGPUBufferUsage_CopyDst|WGPUBufferUsage_MapRead;
  c.texture=source;
  c.readback=wgpuDeviceCreateBuffer(c.device,&d);
  if (!c.readback) return false;
  const uint8_t *pixels=capture_read_padded(c,wgpuDeviceCreateCommandEncoder(c.device,NULL),pitch);
  for (unsigned i=0;i<c.height;i++) memcpy((uint8_t *)dst+(size_t)i*row,pixels+(size_t)i*pitch,row);
  wgpuBufferUnmap(c.readback);
  wgpuBufferRelease(c.readback);
  return true;
}
