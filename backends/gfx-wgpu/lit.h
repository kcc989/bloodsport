#pragma once
#include <string.h>
#include <math.h>
#include <webgpu/wgpu.h>

// Owns GPU resources. Caller borrows the output attachment and decides when
// to finish and submit the encoder. The ABI is packages/gfx/lit.blood.
typedef struct {
  WGPURenderPipeline sun, color;
  WGPUComputePipeline skin;
  WGPUBindGroup caster, surface, deform;
  WGPUBuffer rows, palette;
  uint32_t joints;
  WGPUTextureView shadow, depth;
  WGPUBuffer constants, vertices, indices;
  uint32_t stride, capacity, count, tail, receivers;
} LitPass;

static void lit_close(LitPass *p) {
  if (p->deform) wgpuBindGroupRelease(p->deform);
  if (p->skin) wgpuComputePipelineRelease(p->skin);
  if (p->rows) wgpuBufferRelease(p->rows);
  if (p->palette) wgpuBufferRelease(p->palette);
  if (p->surface) wgpuBindGroupRelease(p->surface);
  if (p->caster) wgpuBindGroupRelease(p->caster);
  if (p->sun) wgpuRenderPipelineRelease(p->sun);
  if (p->color) wgpuRenderPipelineRelease(p->color);
  if (p->depth) wgpuTextureViewRelease(p->depth);
  if (p->shadow) wgpuTextureViewRelease(p->shadow);
  if (p->constants) wgpuBufferRelease(p->constants);
  if (p->vertices) wgpuBufferRelease(p->vertices);
  if (p->indices) wgpuBufferRelease(p->indices);
  *p = (LitPass){0};
}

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

static WGPUBindGroup lit_bind(WGPUDevice device, LitPass *p, bool shadow) {
  WGPUBindGroupEntry entries[] = {
    WGPU_BIND_GROUP_ENTRY_INIT, WGPU_BIND_GROUP_ENTRY_INIT, WGPU_BIND_GROUP_ENTRY_INIT
  };
  entries[0].binding = 0;
  entries[0].buffer = p->constants;
  entries[1].binding = 1;
  entries[1].buffer = p->vertices;
  entries[2].binding = 2;
  entries[2].textureView = p->shadow;
  WGPUBindGroupDescriptor bg = WGPU_BIND_GROUP_DESCRIPTOR_INIT;
  bg.layout = wgpuRenderPipelineGetBindGroupLayout(shadow ? p->sun : p->color, 0);
  if (!bg.layout) return NULL;
  bg.entryCount = shadow ? 2 : 3;
  bg.entries = entries;
  WGPUBindGroup group = wgpuDeviceCreateBindGroup(device, &bg);
  wgpuBindGroupLayoutRelease(bg.layout);
  return group;
}

static bool lit_compute(WGPUDevice device, WGPUQueue queue, LitPass *p,
                        WGPUShaderModule module, const void *bind, uint32_t joints) {
  WGPUComputePipelineDescriptor d = WGPU_COMPUTE_PIPELINE_DESCRIPTOR_INIT;
  d.compute.module = module;
  d.compute.entryPoint = (WGPUStringView){"skin", WGPU_STRLEN};
  p->skin = wgpuDeviceCreateComputePipeline(device, &d);
  p->rows = lit_buffer(device, 48ull*p->stride, WGPUBufferUsage_Storage);
  p->palette = lit_buffer(device, 48ull*p->capacity*joints, WGPUBufferUsage_Storage);
  if (!p->skin || !p->rows || !p->palette) return false;
  wgpuQueueWriteBuffer(queue, p->rows, 0, bind, 48ull*p->stride);
  WGPUBindGroupEntry entries[] = { WGPU_BIND_GROUP_ENTRY_INIT, WGPU_BIND_GROUP_ENTRY_INIT,
                                  WGPU_BIND_GROUP_ENTRY_INIT, WGPU_BIND_GROUP_ENTRY_INIT };
  entries[0].binding = 0;
  entries[0].buffer = p->constants;
  entries[1].binding = 3;
  entries[1].buffer = p->rows;
  entries[2].binding = 4;
  entries[2].buffer = p->palette;
  entries[3].binding = 5;
  entries[3].buffer = p->vertices;
  WGPUBindGroupDescriptor group = WGPU_BIND_GROUP_DESCRIPTOR_INIT;
  group.layout = wgpuComputePipelineGetBindGroupLayout(p->skin, 0);
  if (!group.layout) return false;
  group.entryCount = 4;
  group.entries = entries;
  p->deform = wgpuDeviceCreateBindGroup(device, &group);
  wgpuBindGroupLayoutRelease(group.layout);
  return p->deform != NULL;
}

// indices contains count shared caster indices followed by tail receiver indices.
// Each receiver index is relative to the end of a single instance.
static LitPass lit_open(WGPUDevice device, WGPUQueue queue, WGPUTextureFormat format,
                        uint32_t w, uint32_t h, const uint32_t *indices, uint32_t count,
                        uint32_t tail, uint32_t stride, uint32_t capacity, uint32_t receivers,
                        uint32_t shadow_size, const void *bind, size_t bind_bytes, uint32_t joints) {
  LitPass p = {0};
  if (shadow_size < 256 || shadow_size > 2048 || (shadow_size & (shadow_size-1))) return p;
  if (joints && (!bind || joints > 64 || bind_bytes != 48ull*stride ||
      bind_bytes > (128ull<<20) || 48ull*capacity*joints > (128ull<<20) ||
      (uint64_t)stride*capacity > 65535*64)) return p;
  if (!w || !h || !stride || !capacity || !indices || !count || count%3 || tail%3 ||
      count > UINT32_MAX - tail || (uint64_t)stride*capacity + receivers > (1u<<23)) return p;
  // Immutable bind rows must never address a neighboring instance palette.
  if (joints) for (uint32_t i=0; i<stride; ++i) {
    const unsigned char *row = (const unsigned char *)bind + 48ull*i;
    float position[3], weights[4];
    uint32_t ids[4];
    memcpy(position, row, sizeof position);
    memcpy(ids, row+12, sizeof ids);
    memcpy(weights, row+28, sizeof weights);
    double total = 0;
    for (unsigned j=0; j<4; ++j) {
      if (j < 3 && !isfinite(position[j])) return p;
      if (ids[j] >= joints || !(weights[j] >= 0 && weights[j] <= 1)) return p;
      total += weights[j];
    }
    if (fabs(total-1) > 0.0001) return p;
  }
  for (uint32_t i=0; i<count; ++i) if (indices[i] >= stride) return p;
  for (uint32_t i=count; i<count+tail; ++i)
    if (indices[i] < stride || indices[i] >= stride+receivers) return p;
  static const char code[] = {
#embed "lit.wgsl"
  };
  WGPUShaderSourceWGSL src = WGPU_SHADER_SOURCE_WGSL_INIT;
  src.code = (WGPUStringView){code, sizeof code};
  WGPUShaderModuleDescriptor md = WGPU_SHADER_MODULE_DESCRIPTOR_INIT;
  md.nextInChain = &src.chain;
  WGPUShaderModule module = wgpuDeviceCreateShaderModule(device, &md);
  if (!module) return p;
  WGPUDepthStencilState ds = WGPU_DEPTH_STENCIL_STATE_INIT;
  ds.format = WGPUTextureFormat_Depth32Float;
  ds.depthWriteEnabled = WGPUOptionalBool_True;
  ds.depthCompare = WGPUCompareFunction_Less;
  WGPURenderPipelineDescriptor pd = WGPU_RENDER_PIPELINE_DESCRIPTOR_INIT;
  pd.depthStencil = &ds;
  pd.vertex.module = module;
  pd.vertex.entryPoint = (WGPUStringView){"caster", WGPU_STRLEN};
  p.sun = wgpuDeviceCreateRenderPipeline(device, &pd);
  WGPUColorTargetState output = WGPU_COLOR_TARGET_STATE_INIT;
  output.format = format;
  WGPUFragmentState fs = WGPU_FRAGMENT_STATE_INIT;
  fs.module = module;
  fs.entryPoint = (WGPUStringView){"shade", WGPU_STRLEN};
  fs.targetCount = 1;
  fs.targets = &output;
  pd.vertex.entryPoint = (WGPUStringView){"surface", WGPU_STRLEN};
  pd.fragment = &fs;
  p.color = wgpuDeviceCreateRenderPipeline(device, &pd);
  p.stride = stride;
  p.capacity = capacity;
  p.joints = joints;
  p.shadow = lit_depth(device, shadow_size, shadow_size, true);
  p.depth = lit_depth(device, w, h, false);
  p.vertices = lit_buffer(device, 16ull*(stride*capacity + receivers), WGPUBufferUsage_Storage);
  p.constants = lit_buffer(device, 112, WGPUBufferUsage_Uniform);
  p.indices = lit_buffer(device, 4ull*(count+tail), WGPUBufferUsage_Index);
  if (p.shadow && p.depth && p.sun && p.color && p.vertices && p.constants && p.indices) {
    p.caster = lit_bind(device, &p, true);
    p.surface = lit_bind(device, &p, false);
  }
  bool ready = p.caster && p.surface &&
    (!joints || lit_compute(device, queue, &p, module, bind, joints));
  wgpuShaderModuleRelease(module);
  if (!ready) {
    lit_close(&p);
    return p;
  }
  wgpuQueueWriteBuffer(queue, p.indices, 0, indices, 4ull*(count+tail));
  p.count = count;
  p.tail = tail;
  p.receivers = receivers;
  return p;
}

static bool lit_encode(LitPass *p, WGPUQueue queue, WGPUCommandEncoder encoder,
                       WGPUTextureView target, const void *constants, size_t bytes,
                       const void *vertices, size_t vertex_bytes,
                       const void *palette, size_t palette_bytes) {
  if (!p->surface || !target || !constants || bytes != 112 || !vertices) return false;
  uint32_t layout[4];
  memcpy(layout, (const unsigned char *)constants+96, sizeof layout);
  uint32_t n = layout[1];
  if (layout[0] != p->stride || n > p->capacity || layout[3] != p->joints ||
      vertex_bytes != 16ull*((p->skin ? 0 : p->stride*n) + p->receivers) ||
      (p->skin && (!palette || palette_bytes != 48ull*n*p->joints))) return false;
  wgpuQueueWriteBuffer(queue, p->constants, 0, constants, bytes);
  if (vertex_bytes) wgpuQueueWriteBuffer(queue, p->vertices,
      p->skin ? 16ull*n*p->stride : 0, vertices, vertex_bytes);
  if (n && p->skin) {
    wgpuQueueWriteBuffer(queue, p->palette, 0, palette, palette_bytes);
    WGPUComputePassEncoder compute = wgpuCommandEncoderBeginComputePass(encoder, NULL);
    if (!compute) return false;
    wgpuComputePassEncoderSetPipeline(compute, p->skin);
    wgpuComputePassEncoderSetBindGroup(compute, 0, p->deform, 0, NULL);
    wgpuComputePassEncoderDispatchWorkgroups(compute, (n*p->stride+63)/64, 1, 1);
    wgpuComputePassEncoderEnd(compute);
    wgpuComputePassEncoderRelease(compute);
  }
  for (int shadow=1; shadow>=0; --shadow) {
    if (shadow && (!n || !layout[2])) continue;
    WGPURenderPassDepthStencilAttachment depth = WGPU_RENDER_PASS_DEPTH_STENCIL_ATTACHMENT_INIT;
    depth.view = shadow ? p->shadow : p->depth;
    depth.depthLoadOp = WGPULoadOp_Clear;
    depth.depthStoreOp = shadow ? WGPUStoreOp_Store : WGPUStoreOp_Discard;
    depth.depthClearValue = 1;
    WGPURenderPassColorAttachment color = WGPU_RENDER_PASS_COLOR_ATTACHMENT_INIT;
    color.view = target;
    color.loadOp = WGPULoadOp_Clear;
    color.storeOp = WGPUStoreOp_Store;
    color.clearValue = (WGPUColor){0.05,0.085,0.15,1};
    WGPURenderPassDescriptor rp = WGPU_RENDER_PASS_DESCRIPTOR_INIT;
    rp.depthStencilAttachment = &depth;
    if (!shadow) {
      rp.colorAttachmentCount = 1;
      rp.colorAttachments = &color;
    }
    WGPURenderPassEncoder pass = wgpuCommandEncoderBeginRenderPass(encoder, &rp);
    if (!pass) return false;
    wgpuRenderPassEncoderSetPipeline(pass, shadow ? p->sun : p->color);
    wgpuRenderPassEncoderSetBindGroup(pass, 0, shadow ? p->caster : p->surface, 0, NULL);
    wgpuRenderPassEncoderSetIndexBuffer(pass, p->indices, WGPUIndexFormat_Uint32, 0, WGPU_WHOLE_SIZE);
    if (n) wgpuRenderPassEncoderDrawIndexed(pass, p->count, n, 0, 0, 0);
    if (!shadow && p->tail)
      wgpuRenderPassEncoderDrawIndexed(pass, p->tail, 1, p->count, (int32_t)p->stride*((int32_t)n-1), 0);
    wgpuRenderPassEncoderEnd(pass);
    wgpuRenderPassEncoderRelease(pass);
  }
  return true;
}
