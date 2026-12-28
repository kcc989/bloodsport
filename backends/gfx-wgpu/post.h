#pragma once
#include <webgpu/wgpu.h>

// One owned RGBA8 source. Fragment entry points share this source. The
// caller owns all destination attachments and controls submission order.
typedef struct {
  WGPUDevice device;
  WGPUTexture texture;
  WGPUTextureView view;
  WGPURenderPipeline pipelines[16];
  WGPUBindGroup groups[16];
  uint32_t count,width,height;
} PostTarget;

static inline void post_drop_image(PostTarget *p) {
  for (unsigned i=0;i<p->count;i++) {
    if (p->groups[i]) wgpuBindGroupRelease(p->groups[i]);
    p->groups[i]=NULL;
  }
  if (p->view) wgpuTextureViewRelease(p->view);
  if (p->texture) wgpuTextureRelease(p->texture);
  p->view=NULL;
  p->texture=NULL;
  p->width=p->height=0;
}

static inline void post_close(PostTarget *p) {
  post_drop_image(p);
  for (unsigned i=0;i<p->count;i++) if (p->pipelines[i]) wgpuRenderPipelineRelease(p->pipelines[i]);
  *p=(PostTarget){0};
}

static inline bool post_open(PostTarget *p, WGPUDevice device, WGPUTextureFormat format,
    WGPUStringView code, const char *const *names, uint32_t count) {
  if (!device || p->device || !count || count>16 || !names || !code.data || !code.length) return false;
  for (unsigned i=0;i<count;i++) if (!names[i] || !names[i][0]) return false;
  WGPUShaderSourceWGSL src=WGPU_SHADER_SOURCE_WGSL_INIT;
  src.code=code;
  WGPUShaderModuleDescriptor md=WGPU_SHADER_MODULE_DESCRIPTOR_INIT;
  md.nextInChain=&src.chain;
  WGPUShaderModule module=wgpuDeviceCreateShaderModule(device,&md);
  if (!module) return false;
  WGPUColorTargetState color=WGPU_COLOR_TARGET_STATE_INIT;
  color.format=format;
  WGPUFragmentState frag=WGPU_FRAGMENT_STATE_INIT;
  frag.module=module;
  frag.targetCount=1;
  frag.targets=&color;
  WGPURenderPipelineDescriptor d=WGPU_RENDER_PIPELINE_DESCRIPTOR_INIT;
  d.vertex.module=module;
  d.vertex.entryPoint=(WGPUStringView){"screen",WGPU_STRLEN};
  d.fragment=&frag;
  p->count=count;
  p->device=device;
  for (unsigned i=0;i<count;i++) {
    frag.entryPoint=(WGPUStringView){names[i],WGPU_STRLEN};
    p->pipelines[i]=wgpuDeviceCreateRenderPipeline(device,&d);
    if (!p->pipelines[i]) {
      post_close(p);
      wgpuShaderModuleRelease(module);
      return false;
    }
  }
  wgpuShaderModuleRelease(module);
  return true;
}

static inline bool post_resize(PostTarget *p, uint32_t w, uint32_t h) {
  if (!p->device || !w || !h || w>8192 || h>8192) return false;
  if (w==p->width && h==p->height) return true;
  WGPUTextureDescriptor td=WGPU_TEXTURE_DESCRIPTOR_INIT;
  td.dimension=WGPUTextureDimension_2D;
  td.size=(WGPUExtent3D){w,h,1};
  td.format=WGPUTextureFormat_RGBA8Unorm;
  td.usage=WGPUTextureUsage_TextureBinding | WGPUTextureUsage_RenderAttachment | WGPUTextureUsage_CopySrc;
  PostTarget next={.count=p->count,.width=w,.height=h};
  next.texture=wgpuDeviceCreateTexture(p->device,&td);
  if (!next.texture) return false;
  next.view=wgpuTextureCreateView(next.texture,NULL);
  if (!next.view) {post_drop_image(&next); return false;}
  WGPUBindGroupEntry entry=WGPU_BIND_GROUP_ENTRY_INIT;
  entry.binding=0;
  entry.textureView=next.view;
  WGPUBindGroupDescriptor desc=WGPU_BIND_GROUP_DESCRIPTOR_INIT;
  desc.entryCount=1;
  desc.entries=&entry;
  for (unsigned i=0;i<p->count;i++) {
    desc.layout=wgpuRenderPipelineGetBindGroupLayout(p->pipelines[i],0);
    if (desc.layout) {
      next.groups[i]=wgpuDeviceCreateBindGroup(p->device,&desc);
      wgpuBindGroupLayoutRelease(desc.layout);
    }
    if (!next.groups[i]) {post_drop_image(&next); return false;}
  }
  post_drop_image(p);
  p->width=w; p->height=h;
  p->view=next.view;
  p->texture=next.texture;
  for (unsigned i=0;i<p->count;i++) p->groups[i]=next.groups[i];
  return true;
}

static inline bool post_encode(PostTarget *p, WGPUCommandEncoder enc, WGPUTextureView output, uint32_t stage) {
  if (!enc || !output || !p->view || output==p->view || stage>=p->count) return false;
  WGPURenderPassColorAttachment color=WGPU_RENDER_PASS_COLOR_ATTACHMENT_INIT;
  color.view=output;
  color.loadOp=WGPULoadOp_Clear;
  color.storeOp=WGPUStoreOp_Store;
  color.clearValue=(WGPUColor){0,0,0,1};
  WGPURenderPassDescriptor desc=WGPU_RENDER_PASS_DESCRIPTOR_INIT;
  desc.colorAttachmentCount=1;
  desc.colorAttachments=&color;
  WGPURenderPassEncoder pass=wgpuCommandEncoderBeginRenderPass(enc,&desc);
  if (!pass) return false;
  wgpuRenderPassEncoderSetPipeline(pass,p->pipelines[stage]);
  wgpuRenderPassEncoderSetBindGroup(pass,0,p->groups[stage],0,NULL);
  wgpuRenderPassEncoderDraw(pass,3,1,0,0);
  wgpuRenderPassEncoderEnd(pass);
  wgpuRenderPassEncoderRelease(pass);
  return true;
}
