// Single-slot adaptation of Bloodshot src/linux/geometry.h (MIT, Anomaly 2026).
// See vendor/bloodshot/LICENSE. Device, queue, attachment and encoder are borrowed.
#pragma once
#include <webgpu/wgpu.h>

typedef struct {
  WGPURenderPipeline pipeline;
  WGPUBindGroup group;
  WGPUBuffer uniform, storage;
} TrianglePass;

static void triangle_close(TrianglePass *p) {
  if (p->group) wgpuBindGroupRelease(p->group);
  if (p->pipeline) wgpuRenderPipelineRelease(p->pipeline);
  if (p->storage) wgpuBufferRelease(p->storage);
  if (p->uniform) wgpuBufferRelease(p->uniform);
  *p = (TrianglePass){0};
}

static TrianglePass triangle_open(WGPUDevice device, WGPUTextureFormat format) {
  static const char code[] = {
#embed "geometry.wgsl.inc"
  };
  TrianglePass p = {0};
  WGPUShaderSourceWGSL src = WGPU_SHADER_SOURCE_WGSL_INIT;
  src.code = (WGPUStringView){code, sizeof code};
  WGPUShaderModuleDescriptor md = WGPU_SHADER_MODULE_DESCRIPTOR_INIT;
  md.nextInChain = &src.chain;
  WGPUShaderModule shader = wgpuDeviceCreateShaderModule(device, &md);
  if (!shader) return p;
  WGPUColorTargetState target = WGPU_COLOR_TARGET_STATE_INIT;
  target.format = format;
  WGPUFragmentState fs = WGPU_FRAGMENT_STATE_INIT;
  fs.module = shader;
  fs.entryPoint = (WGPUStringView){"triangle_color", WGPU_STRLEN};
  fs.targetCount = 1;
  fs.targets = &target;
  WGPURenderPipelineDescriptor pd = WGPU_RENDER_PIPELINE_DESCRIPTOR_INIT;
  pd.vertex.module = shader;
  pd.vertex.entryPoint = (WGPUStringView){"triangle", WGPU_STRLEN};
  pd.fragment = &fs;
  pd.primitive.topology = WGPUPrimitiveTopology_TriangleList;
  p.pipeline = wgpuDeviceCreateRenderPipeline(device, &pd);
  wgpuShaderModuleRelease(shader);
  if (!p.pipeline) return p;

  WGPUBufferDescriptor bd = WGPU_BUFFER_DESCRIPTOR_INIT;
  bd.size = 32;
  bd.usage = WGPUBufferUsage_Uniform | WGPUBufferUsage_CopyDst;
  p.uniform = wgpuDeviceCreateBuffer(device, &bd);
  bd.size = 64;
  bd.usage = WGPUBufferUsage_Storage | WGPUBufferUsage_CopyDst;
  p.storage = wgpuDeviceCreateBuffer(device, &bd);
  if (p.uniform && p.storage) {
    WGPUBindGroupEntry entries[] = {WGPU_BIND_GROUP_ENTRY_INIT, WGPU_BIND_GROUP_ENTRY_INIT};
    entries[0].buffer = p.uniform;
    entries[0].binding = 0;
    entries[1].buffer = p.storage;
    entries[1].binding = 4;
    WGPUBindGroupDescriptor bg = WGPU_BIND_GROUP_DESCRIPTOR_INIT;
    bg.layout = wgpuRenderPipelineGetBindGroupLayout(p.pipeline, 0);
    bg.entries = entries;
    bg.entryCount = 2;
    if (bg.layout) {
      p.group = wgpuDeviceCreateBindGroup(device, &bg);
      wgpuBindGroupLayoutRelease(bg.layout);
    }
  }
  if (!p.group) triangle_close(&p);
  return p;
}

// Submit this encoder before reusing the slot. The queue copies both records.
static bool triangle_encode(TrianglePass *p, WGPUQueue queue, WGPUCommandEncoder encoder,
                            WGPUTextureView view, uint32_t w, uint32_t h,
                            const void *record, size_t size) {
  if (!p->group || !w || !h || !record || size != 64 || !view) return false;
  const float geometry[8] = {0, 0, 0, 0, w, h, 0, 0};
  wgpuQueueWriteBuffer(queue, p->uniform, 0, geometry, sizeof geometry);
  wgpuQueueWriteBuffer(queue, p->storage, 0, record, size);
  WGPURenderPassColorAttachment color = WGPU_RENDER_PASS_COLOR_ATTACHMENT_INIT;
  color.view = view;
  color.loadOp = WGPULoadOp_Clear;
  color.storeOp = WGPUStoreOp_Store;
  color.clearValue = (WGPUColor){0.035, 0.05, 0.10, 1};
  WGPURenderPassDescriptor rp = WGPU_RENDER_PASS_DESCRIPTOR_INIT;
  rp.colorAttachmentCount = 1;
  rp.colorAttachments = &color;
  WGPURenderPassEncoder pass = wgpuCommandEncoderBeginRenderPass(encoder, &rp);
  if (!pass) return false;
  wgpuRenderPassEncoderSetPipeline(pass, p->pipeline);
  wgpuRenderPassEncoderSetBindGroup(pass, 0, p->group, 0, NULL);
  wgpuRenderPassEncoderDraw(pass, 3, 1, 0, 0);
  wgpuRenderPassEncoderEnd(pass);
  wgpuRenderPassEncoderRelease(pass);
  return true;
}
