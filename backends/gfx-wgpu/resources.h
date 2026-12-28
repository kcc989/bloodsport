#pragma once
#include <webgpu/wgpu.h>

static WGPUTextureView lit_depth(WGPUDevice device, uint32_t w, uint32_t h, bool sampled) {
  WGPUTextureDescriptor d = WGPU_TEXTURE_DESCRIPTOR_INIT;
  d.size = (WGPUExtent3D){w,h,1};
  d.format = WGPUTextureFormat_Depth32Float;
  d.usage = WGPUTextureUsage_RenderAttachment | (sampled ? WGPUTextureUsage_TextureBinding : 0);
  WGPUTexture t = wgpuDeviceCreateTexture(device, &d);
  if (!t) return NULL;
  WGPUTextureView v = wgpuTextureCreateView(t, NULL);
  wgpuTextureRelease(t);
  return v;
}

static WGPUBuffer lit_buffer(WGPUDevice device, size_t bytes, WGPUBufferUsage usage) {
  WGPUBufferDescriptor d = WGPU_BUFFER_DESCRIPTOR_INIT;
  d.size = bytes;
  d.usage = usage | WGPUBufferUsage_CopyDst;
  return wgpuDeviceCreateBuffer(device, &d);
}
