#pragma once
// Include the application-generated header declaring gfx_Draw, gfx_DrawPass
// and gfx_Solid first. Borrow device and queue. Keep every owner at a stable
// address and release children before the context. No implicit submission.
#include <math.h>
#include <stdint.h>
#include "resources.h"

typedef struct {
  WGPUDevice device;
  WGPUQueue queue;
  WGPURenderPipeline pipeline[2];
  WGPUBuffer view, draws;
  uint32_t capacity;
} DrawList;
typedef struct {
  DrawList *owner;
  WGPUBuffer vertices, indices;
  uint32_t capacity, count;
} DrawMesh;
typedef struct {
  DrawList *owner;
  WGPUBuffer paint;
  WGPUBindGroup groups[2];
} DrawMaterial;
typedef struct {
  DrawList *owner;
  WGPUTextureView depth;
  uint32_t width, height;
} DrawTarget;

static inline void dl_close(DrawList *s) {
  for (int i=0;i<2;i++) if (s->pipeline[i]) wgpuRenderPipelineRelease(s->pipeline[i]);
  if (s->view) wgpuBufferRelease(s->view);
  if (s->draws) wgpuBufferRelease(s->draws);
  *s = (DrawList){0};
}

static inline bool dl_open(DrawList *s, WGPUDevice device, WGPUQueue queue,
                           WGPUTextureFormat format, uint32_t capacity) {
  if (!s || s->device || !device || !queue || !capacity || capacity > (1u<<21)) return false;
  static const char code[] = {
#embed "list.wgsl"
  };
  WGPUShaderSourceWGSL source = WGPU_SHADER_SOURCE_WGSL_INIT;
  source.code = (WGPUStringView){code,sizeof code};
  WGPUShaderModuleDescriptor md = WGPU_SHADER_MODULE_DESCRIPTOR_INIT;
  md.nextInChain = &source.chain;
  WGPUShaderModule module = wgpuDeviceCreateShaderModule(device,&md);
  if (!module) return false;
  WGPUVertexAttribute position = WGPU_VERTEX_ATTRIBUTE_INIT;
  position.format = WGPUVertexFormat_Float32x3;
  WGPUVertexBufferLayout layout = WGPU_VERTEX_BUFFER_LAYOUT_INIT;
  layout.arrayStride = 12;
  layout.attributeCount = 1;
  layout.attributes = &position;
  WGPUColorTargetState output = WGPU_COLOR_TARGET_STATE_INIT;
  output.format = format;
  WGPUFragmentState fs = WGPU_FRAGMENT_STATE_INIT;
  fs.module = module;
  fs.targetCount = 1;
  fs.targets = &output;
  WGPUDepthStencilState depth = WGPU_DEPTH_STENCIL_STATE_INIT;
  depth.format = WGPUTextureFormat_Depth32Float;
  WGPURenderPipelineDescriptor pd = WGPU_RENDER_PIPELINE_DESCRIPTOR_INIT;
  pd.vertex.module = module;
  pd.vertex.entryPoint = (WGPUStringView){"project",WGPU_STRLEN};
  pd.vertex.bufferCount = 1;
  pd.vertex.buffers = &layout;
  pd.depthStencil = &depth;
  pd.fragment = &fs;
  for (int i=0;i<2;i++) {
    pd.primitive.topology = i ? WGPUPrimitiveTopology_LineList : WGPUPrimitiveTopology_TriangleList;
    fs.entryPoint = (WGPUStringView){i ? "ink" : "shade",WGPU_STRLEN};
    depth.depthWriteEnabled = i ? WGPUOptionalBool_False : WGPUOptionalBool_True;
    depth.depthCompare = i ? WGPUCompareFunction_LessEqual : WGPUCompareFunction_Less;
    s->pipeline[i] = wgpuDeviceCreateRenderPipeline(device,&pd);
  }
  wgpuShaderModuleRelease(module);
  s->view = lit_buffer(device,96,WGPUBufferUsage_Uniform);
  s->draws = lit_buffer(device,64ull*capacity,WGPUBufferUsage_Storage);
  if (!s->pipeline[0] || !s->pipeline[1] || !s->view || !s->draws) {
    dl_close(s);
    return false;
  }
  s->capacity = capacity;
  s->device = device;
  s->queue = queue;
  return true;
}

static inline void dl_target_close(DrawTarget *target) {
  if (target->depth) wgpuTextureViewRelease(target->depth);
  *target = (DrawTarget){0};
}

static inline bool dl_resize(DrawList *s, DrawTarget *target, uint32_t w, uint32_t h) {
  if (!s->device || (target->owner && target->owner!=s) || !w || !h || w>8192 || h>8192) return false;
  if (target->width==w && target->height==h) return true;
  WGPUTextureView depth = lit_depth(s->device,w,h,false);
  if (!depth) return false;
  dl_target_close(target);
  *target = (DrawTarget){s,depth,w,h};
  return true;
}

static inline bool dl_finite(const float *data, size_t count) {
  if (count && !data) return false;
  for (size_t i=0;i<count;i++) if (!isfinite(data[i])) return false;
  return true;
}

static inline void dl_mesh_close(DrawMesh *m) {
  if (m->vertices) wgpuBufferRelease(m->vertices);
  if (m->indices) wgpuBufferRelease(m->indices);
  *m = (DrawMesh){0};
}

static inline bool dl_update(DrawMesh *m, const float *xyz, size_t floats) {
  if (!m->owner || !m->owner->device || floats>3ull*m->capacity ||
      (m->indices ? floats!=3ull*m->capacity : floats%6!=0) || !dl_finite(xyz,floats)) return false;
  if (floats) wgpuQueueWriteBuffer(m->owner->queue,m->vertices,0,xyz,4*floats);
  if (!m->indices) m->count = floats/3;
  return true;
}

static inline bool dl_lines(DrawList *s, DrawMesh *m, uint32_t capacity) {
  if (!s->device || m->owner || !capacity || capacity>(1u<<24)) return false;
  m->vertices = lit_buffer(s->device,12ull*capacity,WGPUBufferUsage_Vertex);
  if (!m->vertices) return false;
  m->owner = s;
  m->capacity = capacity;
  return true;
}

static inline bool dl_mesh(DrawList *s, DrawMesh *m, const float *xyz, size_t floats,
                           const uint32_t *indices, size_t count) {
  if (floats%3 || floats/3>(1u<<24) || !indices || !count || count%3 || count>(1u<<26)) return false;
  for (size_t i=0;i<count;i++) if (indices[i]>=floats/3) return false;
  if (!dl_lines(s,m,floats/3)) return false;
  m->indices = lit_buffer(s->device,4ull*count,WGPUBufferUsage_Index);
  if (!m->indices || !dl_update(m,xyz,floats)) {
    dl_mesh_close(m);
    return false;
  }
  wgpuQueueWriteBuffer(s->queue,m->indices,0,indices,4*count);
  m->count = count;
  return true;
}

static inline void dl_material_close(DrawMaterial *m) {
  for (int i=0;i<2;i++) if (m->groups[i]) wgpuBindGroupRelease(m->groups[i]);
  if (m->paint) wgpuBufferRelease(m->paint);
  *m = (DrawMaterial){0};
}

static inline bool dl_paint(DrawMaterial *m, gfx_Solid color) {
  if (!m->owner || !m->owner->device || !dl_finite(color.color,4)) return false;
  wgpuQueueWriteBuffer(m->owner->queue,m->paint,0,&color,16);
  return true;
}

static inline bool dl_material(DrawList *s, DrawMaterial *m, gfx_Solid color) {
  if (m->owner || !s->device) return false;
  m->owner = s;
  m->paint = lit_buffer(s->device,16,WGPUBufferUsage_Uniform);
  if (!m->paint || !dl_paint(m,color)) {
    dl_material_close(m);
    return false;
  }
  WGPUBindGroupEntry e[] = {WGPU_BIND_GROUP_ENTRY_INIT,WGPU_BIND_GROUP_ENTRY_INIT,WGPU_BIND_GROUP_ENTRY_INIT};
  e[0].binding=0; e[0].buffer=s->view;
  e[1].binding=1; e[1].buffer=s->draws;
  e[2].binding=2; e[2].buffer=m->paint;
  WGPUBindGroupDescriptor desc = WGPU_BIND_GROUP_DESCRIPTOR_INIT;
  desc.entryCount=3;
  desc.entries=e;
  for (int i=0;i<2;i++) {
    desc.layout = wgpuRenderPipelineGetBindGroupLayout(s->pipeline[i],0);
    if (desc.layout) {
      m->groups[i] = wgpuDeviceCreateBindGroup(s->device,&desc);
      wgpuBindGroupLayoutRelease(desc.layout);
    }
    if (!m->groups[i]) {
      dl_material_close(m);
      return false;
    }
  }
  return true;
}

static inline bool dl_encode(DrawList *s, WGPUCommandEncoder enc, DrawTarget *target,
    WGPUTextureView color, const gfx_DrawPass *pass, const gfx_Draw *draws, size_t n,
    const DrawMesh *meshes, size_t nm, const DrawMaterial *materials, size_t np) {
  if (!s->device || !enc || !color || target->owner!=s || !pass || n>s->capacity ||
      (n && (!draws || !meshes || !materials))) return false;
  const gfx_Camera *camera = &pass->camera;
  const float *sun = pass->illumination;
  if (!dl_finite(camera->right,4) || !dl_finite(camera->up,4) || !dl_finite(camera->forward,4) ||
      !dl_finite(camera->eye,4) || !dl_finite(pass->clear,4) || !dl_finite(sun,4) ||
      camera->forward[3]<=0 || camera->eye[3]<=camera->forward[3] ||
      (!sun[0] && !sun[1] && !sun[2])) return false;
  for (size_t i=0;i<n;i++) {
    const gfx_Draw *d = &draws[i];
    if (d->mesh>=nm || d->material>=np || materials[d->material].owner!=s ||
        !dl_finite(d->x,4) || !dl_finite(d->y,4) || !dl_finite(d->z,4)) return false;
    const DrawMesh *m = &meshes[d->mesh];
    unsigned step = m->indices ? 3 : 2;
    if (m->owner!=s || !d->count || d->first%step || d->count%step ||
        d->first>m->count || d->count>m->count-d->first) return false;
  }
  wgpuQueueWriteBuffer(s->queue,s->view,0,pass,sizeof *pass);
  if (n) wgpuQueueWriteBuffer(s->queue,s->draws,0,draws,n*sizeof *draws);
  WGPURenderPassColorAttachment output = WGPU_RENDER_PASS_COLOR_ATTACHMENT_INIT;
  output.view=color;
  output.loadOp=WGPULoadOp_Clear;
  output.storeOp=WGPUStoreOp_Store;
  output.clearValue=(WGPUColor){pass->clear[0],pass->clear[1],pass->clear[2],pass->clear[3]};
  WGPURenderPassDepthStencilAttachment depth = WGPU_RENDER_PASS_DEPTH_STENCIL_ATTACHMENT_INIT;
  depth.view=target->depth;
  depth.depthLoadOp=WGPULoadOp_Clear;
  depth.depthClearValue=1;
  depth.depthStoreOp=WGPUStoreOp_Discard;
  WGPURenderPassDescriptor desc = WGPU_RENDER_PASS_DESCRIPTOR_INIT;
  desc.colorAttachmentCount=1;
  desc.colorAttachments=&output;
  desc.depthStencilAttachment=&depth;
  WGPURenderPassEncoder rp=wgpuCommandEncoderBeginRenderPass(enc,&desc);
  if (!rp) return false;
  for (size_t i=0;i<n;i++) {
    const gfx_Draw *d = &draws[i];
    const DrawMesh *m = &meshes[d->mesh];
    int lines = !m->indices;
    wgpuRenderPassEncoderSetPipeline(rp,s->pipeline[lines]);
    wgpuRenderPassEncoderSetBindGroup(rp,0,materials[d->material].groups[lines],0,NULL);
    wgpuRenderPassEncoderSetVertexBuffer(rp,0,m->vertices,0,WGPU_WHOLE_SIZE);
    if (lines) wgpuRenderPassEncoderDraw(rp,d->count,1,d->first,i);
    else {
      wgpuRenderPassEncoderSetIndexBuffer(rp,m->indices,WGPUIndexFormat_Uint32,0,WGPU_WHOLE_SIZE);
      wgpuRenderPassEncoderDrawIndexed(rp,d->count,1,d->first,0,i);
    }
  }
  wgpuRenderPassEncoderEnd(rp);
  wgpuRenderPassEncoderRelease(rp);
  return true;
}
