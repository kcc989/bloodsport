#pragma once
// Include the application's generated gfx_Command header first.
#include <webgpu/wgpu.h>
#include <stdint.h>
#include <stddef.h>

typedef uint32_t (*GfxValidate)(gfx_Command *,size_t,const gfx_Command *,size_t,uint32_t,uint32_t);
typedef struct {
  WGPUBuffer buffer;
  WGPUTexture texture;
  WGPUTextureView view;
  WGPUSampler sampler;
  WGPUComputePipeline compute;
  WGPURenderPipeline render;
  WGPUBindGroup group;
} GfxObject;
typedef struct {
  WGPUDevice device;
  WGPUQueue queue;
  WGPUTextureFormat format;
  GfxValidate validate;
  gfx_Command slots[64];
  GfxObject objects[64];
  unsigned live;
} GfxCommands;

static inline void gfx_release_object(GfxObject *obj) {
  if (obj->group) wgpuBindGroupRelease(obj->group);
  if (obj->compute) wgpuComputePipelineRelease(obj->compute);
  if (obj->render) wgpuRenderPipelineRelease(obj->render);
  if (obj->sampler) wgpuSamplerRelease(obj->sampler);
  if (obj->view) wgpuTextureViewRelease(obj->view);
  if (obj->texture) wgpuTextureRelease(obj->texture);
  if (obj->buffer) wgpuBufferRelease(obj->buffer);
  *obj=(GfxObject){0};
}

static inline void gfx_commands_close(GfxCommands *ctx) {
  for (unsigned i=0;i<64;i++) gfx_release_object(&ctx->objects[i]);
  *ctx=(GfxCommands){0};
}

static inline bool gfx_make_pipeline(GfxCommands *ctx,GfxObject *obj,WGPUStringView code,bool compute) {
  WGPUShaderSourceWGSL source=WGPU_SHADER_SOURCE_WGSL_INIT;
  source.code=code;
  WGPUShaderModuleDescriptor md=WGPU_SHADER_MODULE_DESCRIPTOR_INIT;
  md.nextInChain=&source.chain;
  WGPUShaderModule module=wgpuDeviceCreateShaderModule(ctx->device,&md);
  if (!module) return false;
  if (compute) {
    WGPUComputePipelineDescriptor d=WGPU_COMPUTE_PIPELINE_DESCRIPTOR_INIT;
    d.compute.module=module;
    d.compute.entryPoint=(WGPUStringView){"cs",2};
    obj->compute=wgpuDeviceCreateComputePipeline(ctx->device,&d);
  } else {
    WGPUColorTargetState color=WGPU_COLOR_TARGET_STATE_INIT;
    color.format=ctx->format;
    WGPUFragmentState frag=WGPU_FRAGMENT_STATE_INIT;
    frag.module=module;
    frag.entryPoint=(WGPUStringView){"fs",2};
    frag.targetCount=1;
    frag.targets=&color;
    WGPURenderPipelineDescriptor d=WGPU_RENDER_PIPELINE_DESCRIPTOR_INIT;
    d.vertex.module=module;
    d.vertex.entryPoint=(WGPUStringView){"vs",2};
    d.fragment=&frag;
    obj->render=wgpuDeviceCreateRenderPipeline(ctx->device,&d);
  }
  wgpuShaderModuleRelease(module);
  return obj->compute || obj->render;
}

static inline bool gfx_make_group(GfxCommands *ctx,GfxObject *obj,const uint32_t *a) {
  GfxObject *p=&ctx->objects[a[0]%64];
  WGPUBindGroupDescriptor d=WGPU_BIND_GROUP_DESCRIPTOR_INIT;
  d.layout=p->compute ? wgpuComputePipelineGetBindGroupLayout(p->compute,0) :
                        wgpuRenderPipelineGetBindGroupLayout(p->render,0);
  if (!d.layout) return false;
  WGPUBindGroupEntry entries[4];
  for (unsigned j=0;j<4 && a[j+1];j++) {
    GfxObject *r=&ctx->objects[a[j+1]%64];
    entries[j]=WGPU_BIND_GROUP_ENTRY_INIT;
    entries[j].binding=j;
    entries[j].buffer=r->buffer;
    entries[j].textureView=r->view;
    entries[j].sampler=r->sampler;
    d.entryCount++;
  }
  d.entries=entries;
  obj->group=wgpuDeviceCreateBindGroup(ctx->device,&d);
  wgpuBindGroupLayoutRelease(d.layout);
  return obj->group!=NULL;
}

// Validate against the context's private Blood table. Setup and disposal may
// precede passes. Nothing can be overwritten between encoding and submission.
static inline bool gfx_issue(GfxCommands *ctx,const gfx_Command *ops,size_t count,
    const void *payload,uint32_t length,const WGPUStringView *shaders,uint32_t n,WGPUTextureView output) {
  if (!ctx->device || !ctx->queue || !ctx->validate || !ops || !count || count>4096 ||
      (!payload && length) || (!shaders && n)) return false;
  for (size_t i=0;i<count;i++) if (!output && ops[i].code==9) return false;
  if (!ctx->validate(ctx->slots,64,ops,count,length,n)) return false;
  WGPUDevice device=ctx->device;
  WGPUCommandEncoder enc=NULL;
  const uint8_t *bytes=payload;
  for (size_t i=0;i<count-1;i++) {
    unsigned code=ops[i].code,k=ops[i].id%64;
    const uint32_t *a=ops[i].args;
    GfxObject *obj=&ctx->objects[k];
    switch (code) {
      case 1: {
        WGPUBufferDescriptor d=WGPU_BUFFER_DESCRIPTOR_INIT;
        d.size=a[0];
        d.usage=WGPUBufferUsage_CopyDst|(a[1]?WGPUBufferUsage_Uniform:WGPUBufferUsage_Storage);
        obj->buffer=wgpuDeviceCreateBuffer(device,&d);
        if (!obj->buffer) goto fail;
        break;
      }
      case 2: {
        WGPUTextureDescriptor d=WGPU_TEXTURE_DESCRIPTOR_INIT;
        d.format=WGPUTextureFormat_RGBA8Unorm;
        d.size=(WGPUExtent3D){a[0],a[1],1};
        d.usage=WGPUTextureUsage_TextureBinding|WGPUTextureUsage_CopyDst;
        obj->texture=wgpuDeviceCreateTexture(device,&d);
        if (!obj->texture) goto fail;
        obj->view=wgpuTextureCreateView(obj->texture,NULL);
        if (!obj->view) goto fail;
        WGPUTexelCopyTextureInfo dest=WGPU_TEXEL_COPY_TEXTURE_INFO_INIT;
        dest.texture=obj->texture;
        WGPUTexelCopyBufferLayout layout=WGPU_TEXEL_COPY_BUFFER_LAYOUT_INIT;
        layout.bytesPerRow=4*a[0];
        wgpuQueueWriteTexture(ctx->queue,&dest,bytes+a[2],4*a[0]*a[1],&layout,&d.size);
        break;
      }
      case 3: {
        WGPUSamplerDescriptor d=WGPU_SAMPLER_DESCRIPTOR_INIT;
        d.magFilter=d.minFilter=a[0]?WGPUFilterMode_Linear:WGPUFilterMode_Nearest;
        d.addressModeU=d.addressModeV=a[1]?WGPUAddressMode_Repeat:WGPUAddressMode_ClampToEdge;
        obj->sampler=wgpuDeviceCreateSampler(device,&d);
        if (!obj->sampler) goto fail;
        break;
      }
      case 4: case 5:
        if (!gfx_make_pipeline(ctx,obj,shaders[a[0]],code==4)) goto fail;
        break;
      case 6:
        if (!gfx_make_group(ctx,obj,a)) goto fail;
        break;
      case 7:
        wgpuQueueWriteBuffer(ctx->queue,obj->buffer,a[0],bytes+a[1],a[2]);
        continue;
      case 8: case 9: {
        if (!enc) enc=wgpuDeviceCreateCommandEncoder(device,NULL);
        if (!enc) goto fail;
        GfxObject *p=&ctx->objects[ctx->slots[k].args[0]%64];
        if (code==8) {
          WGPUComputePassDescriptor d=WGPU_COMPUTE_PASS_DESCRIPTOR_INIT;
          WGPUComputePassEncoder pass=wgpuCommandEncoderBeginComputePass(enc,&d);
          if (!pass) goto fail;
          wgpuComputePassEncoderSetPipeline(pass,p->compute);
          wgpuComputePassEncoderSetBindGroup(pass,0,obj->group,0,NULL);
          wgpuComputePassEncoderDispatchWorkgroups(pass,a[0],a[1],a[2]);
          wgpuComputePassEncoderEnd(pass);
          wgpuComputePassEncoderRelease(pass);
        } else {
          WGPURenderPassColorAttachment color=WGPU_RENDER_PASS_COLOR_ATTACHMENT_INIT;
          color.view=output;
          color.loadOp=WGPULoadOp_Clear;
          color.storeOp=WGPUStoreOp_Store;
          color.clearValue=(WGPUColor){(a[2]>>24)/255.,((a[2]>>16)&255)/255.,((a[2]>>8)&255)/255.,(a[2]&255)/255.};
          WGPURenderPassDescriptor d=WGPU_RENDER_PASS_DESCRIPTOR_INIT;
          d.colorAttachmentCount=1;
          d.colorAttachments=&color;
          WGPURenderPassEncoder pass=wgpuCommandEncoderBeginRenderPass(enc,&d);
          if (!pass) goto fail;
          wgpuRenderPassEncoderSetPipeline(pass,p->render);
          wgpuRenderPassEncoderSetBindGroup(pass,0,obj->group,0,NULL);
          wgpuRenderPassEncoderDraw(pass,a[0],a[1],0,0);
          wgpuRenderPassEncoderEnd(pass);
          wgpuRenderPassEncoderRelease(pass);
        }
        continue;
      }
      case 10:
        gfx_release_object(obj);
        ctx->live--;
        continue;
      default: goto fail;
    }
    ctx->live++;
  }
  if (enc) {
    WGPUCommandBuffer cmd=wgpuCommandEncoderFinish(enc,NULL);
    if (!cmd) goto fail;
    wgpuQueueSubmit(ctx->queue,1,&cmd);
    wgpuCommandBufferRelease(cmd);
    wgpuCommandEncoderRelease(enc);
  }
  return true;
fail:
  if (enc) wgpuCommandEncoderRelease(enc);
  gfx_commands_close(ctx);
  return false;
}
