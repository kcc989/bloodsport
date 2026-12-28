#pragma once
// Include the application's generated gfx_Command header first.
#include <webgpu/wgpu.h>
#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
#include <string.h>

typedef uint32_t (*GfxStream)(gfx_Command *,size_t,const gfx_Command *,size_t,const uint8_t *,size_t,uint32_t);
typedef uint32_t (*GfxValidate)(gfx_Command *,size_t,const gfx_Command *,size_t,uint32_t,uint32_t);
typedef struct {
  WGPUBuffer buffer;
  WGPUTexture texture;
  WGPUTextureView view;
  WGPUSampler sampler;
  WGPUComputePipeline compute;
  WGPURenderPipeline render;
  WGPUBindGroup group;
  uint32_t dynamic,windows[2];
} GfxObject;
typedef struct {
  WGPUDevice device;
  WGPUQueue queue;
  WGPUTextureFormat format;
  GfxValidate validate;
  GfxStream stream;
  uint32_t width,height;
  gfx_Command slots[64];
  GfxObject objects[64];
  unsigned live;
  WGPUQuerySet timestamps; // optional borrowed timestamp set, two queries per pass
  uint32_t used;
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

static inline WGPUPipelineLayout gfx_uniform_layout(WGPUDevice device,const GfxObject *p) {
  WGPUBindGroupLayoutEntry entries[2];
  for (uint32_t i=0;i<p->dynamic;i++) {
    entries[i]=WGPU_BIND_GROUP_LAYOUT_ENTRY_INIT;
    entries[i].binding=i;
    entries[i].visibility=WGPUShaderStage_Vertex|WGPUShaderStage_Fragment;
    entries[i].buffer=WGPU_BUFFER_BINDING_LAYOUT_INIT;
    entries[i].buffer.type=WGPUBufferBindingType_Uniform;
    entries[i].buffer.hasDynamicOffset=true;
    entries[i].buffer.minBindingSize=p->windows[i];
  }
  WGPUBindGroupLayoutDescriptor group=WGPU_BIND_GROUP_LAYOUT_DESCRIPTOR_INIT;
  group.entryCount=p->dynamic;
  group.entries=entries;
  WGPUBindGroupLayout layout=wgpuDeviceCreateBindGroupLayout(device,&group);
  if (!layout) return NULL;
  WGPUPipelineLayoutDescriptor desc=WGPU_PIPELINE_LAYOUT_DESCRIPTOR_INIT;
  desc.bindGroupLayoutCount=1;
  desc.bindGroupLayouts=&layout;
  WGPUPipelineLayout result=wgpuDeviceCreatePipelineLayout(device,&desc);
  wgpuBindGroupLayoutRelease(layout);
  return result;
}

static inline WGPUTextureFormat gfx_depth_format(uint32_t code) {
  return code==1?WGPUTextureFormat_Depth16Unorm:
         code==2?WGPUTextureFormat_Depth24Plus:WGPUTextureFormat_Depth32Float;
}

static inline const WGPUPassTimestampWrites *gfx_stamp(GfxCommands *ctx,WGPUPassTimestampWrites *stamp) {
  if (!ctx->timestamps) return NULL;
  stamp->querySet=ctx->timestamps;
  stamp->beginningOfPassWriteIndex=ctx->used++;
  stamp->endOfPassWriteIndex=ctx->used++;
  return stamp;
}

static inline WGPURenderPassEncoder gfx_begin_render(GfxCommands *ctx,WGPUCommandEncoder enc,
    WGPUTextureView output,const gfx_Command *op) {
  const uint32_t *a=op->args;
  WGPURenderPassColorAttachment colors[2];
  WGPURenderPassDescriptor d=WGPU_RENDER_PASS_DESCRIPTOR_INIT;
  WGPUPassTimestampWrites stamp=WGPU_PASS_TIMESTAMP_WRITES_INIT;
  d.timestampWrites=gfx_stamp(ctx,&stamp);
  d.colorAttachmentCount=a[2]&256?0:a[0] && !(a[2]&64)?2:1;
  d.colorAttachments=colors;
  for (unsigned i=0;i<d.colorAttachmentCount;i++) {
    uint32_t id=i?a[0]:op->id, flags=a[2]>>(2*i),c=a[3+i];
    colors[i]=WGPU_RENDER_PASS_COLOR_ATTACHMENT_INIT;
    if (a[2]&64) colors[i].resolveTarget=ctx->objects[a[0]%64].view;
    colors[i].view=id?ctx->objects[id%64].view:output;
    colors[i].loadOp=flags&1?WGPULoadOp_Load:WGPULoadOp_Clear;
    colors[i].storeOp=flags&2?WGPUStoreOp_Discard:WGPUStoreOp_Store;
    colors[i].clearValue=(WGPUColor){(c>>24)/255.,((c>>16)&255)/255.,((c>>8)&255)/255.,(c&255)/255.};
  }
  WGPURenderPassDepthStencilAttachment depth=WGPU_RENDER_PASS_DEPTH_STENCIL_ATTACHMENT_INIT;
  if (a[1]) {
    depth.view=ctx->objects[a[1]%64].view;
    depth.depthLoadOp=a[2]&16?WGPULoadOp_Load:WGPULoadOp_Clear;
    depth.depthStoreOp=a[2]&32?WGPUStoreOp_Discard:WGPUStoreOp_Store;
    if (a[2]&128) {
      depth.stencilLoadOp=depth.depthLoadOp;
      depth.stencilStoreOp=depth.depthStoreOp;
      depth.stencilClearValue=a[4];
    }
    memcpy(&depth.depthClearValue,&a[5],sizeof(float));
    d.depthStencilAttachment=&depth;
  }
  return wgpuCommandEncoderBeginRenderPass(enc,&d);
}

static inline bool gfx_make_pipeline(GfxCommands *ctx,GfxObject *obj,WGPUStringView code,bool compute,const uint32_t *a,uint32_t id) {
  char label[64];
  snprintf(label,sizeof label,"gfx %u shader %u",id,a[0]);
  WGPUStringView name={label,strlen(label)};
  WGPUShaderSourceWGSL source=WGPU_SHADER_SOURCE_WGSL_INIT;
  source.code=code;
  WGPUShaderModuleDescriptor md=WGPU_SHADER_MODULE_DESCRIPTOR_INIT;
  md.label=name;
  md.nextInChain=&source.chain;
  WGPUShaderModule module=wgpuDeviceCreateShaderModule(ctx->device,&md);
  if (!module) return false;
  if (compute) {
    WGPUComputePipelineDescriptor d=WGPU_COMPUTE_PIPELINE_DESCRIPTOR_INIT;
    d.label=name;
    d.compute.module=module;
    d.compute.entryPoint=(WGPUStringView){"cs",2};
    obj->compute=wgpuDeviceCreateComputePipeline(ctx->device,&d);
  } else {
    WGPUColorTargetState color=WGPU_COLOR_TARGET_STATE_INIT;
    color.format=(a[4]&8192)?WGPUTextureFormat_RGBA16Float:(a[4]&8)?WGPUTextureFormat_RGBA8Unorm:ctx->format;
    WGPUFragmentState frag=WGPU_FRAGMENT_STATE_INIT;
    frag.module=module;
    frag.entryPoint=(WGPUStringView){"fs",2};
    frag.targetCount=(a[4]&16)?2:1;
    WGPURenderPipelineDescriptor d=WGPU_RENDER_PIPELINE_DESCRIPTOR_INIT;
    d.label=name;
    d.vertex.module=module;
    d.vertex.entryPoint=(WGPUStringView){"vs",2};
    WGPUVertexAttribute attrs[2]={WGPU_VERTEX_ATTRIBUTE_INIT,WGPU_VERTEX_ATTRIBUTE_INIT};
    WGPUVertexBufferLayout layout=WGPU_VERTEX_BUFFER_LAYOUT_INIT;
    if (a[1]) {
      const WGPUVertexFormat formats[]={(WGPUVertexFormat)0,WGPUVertexFormat_Float32,
          WGPUVertexFormat_Float32x2,WGPUVertexFormat_Float32x3,WGPUVertexFormat_Float32x4};
      layout.arrayStride=a[1];
      layout.attributeCount=a[3]?2:1;
      layout.attributes=attrs;
      attrs[0].format=formats[a[2]];
      attrs[1].format=formats[a[3]];
      attrs[1].offset=4*a[2];
      attrs[1].shaderLocation=1;
      d.vertex.bufferCount=1;
      d.vertex.buffers=&layout;
    }
    WGPUDepthStencilState depth=WGPU_DEPTH_STENCIL_STATE_INIT;
    depth.format=gfx_depth_format((a[4]>>10)&3);
    depth.depthWriteEnabled=WGPUOptionalBool_True;
    depth.depthCompare=WGPUCompareFunction_Less;
    if (a[4]&384) {
      depth.format=WGPUTextureFormat_Depth24PlusStencil8;
      depth.stencilFront.compare=a[4]&128?WGPUCompareFunction_Always:WGPUCompareFunction_Equal;
      depth.stencilFront.passOp=a[4]&128?WGPUStencilOperation_Replace:WGPUStencilOperation_Keep;
      depth.stencilBack=depth.stencilFront;
      depth.stencilReadMask=255;
      depth.stencilWriteMask=a[4]&128?255:0;
    }
    if (a[4]&64) d.multisample.count=4;
    if (a[4]&1) d.depthStencil=&depth;
    if (a[4]&2) d.primitive.cullMode=WGPUCullMode_Back;
    WGPUBlendState blend=WGPU_BLEND_STATE_INIT;
    blend.color.srcFactor=(a[4]&4096)?WGPUBlendFactor_One:WGPUBlendFactor_SrcAlpha;
    blend.alpha.srcFactor=WGPUBlendFactor_One;
    blend.color.dstFactor=blend.alpha.dstFactor=WGPUBlendFactor_OneMinusSrcAlpha;
    if (a[4]&4) color.blend=&blend;
    WGPUColorTargetState targets[]={color,color};
    targets[1].format=WGPUTextureFormat_RGBA8Unorm;
    frag.targets=targets;
    obj->dynamic=(a[4]&32)!=0;
    if (obj->dynamic) {
      obj->windows[0]=a[5]?16*(a[5]&65535):16;
      obj->windows[1]=16*(a[5]>>16);
      if (obj->windows[1]) obj->dynamic=2;
      d.layout=gfx_uniform_layout(ctx->device,obj);
      if (!d.layout) {wgpuShaderModuleRelease(module); return false;}
    }
    if (!(a[4]&512)) d.fragment=&frag;
    obj->render=wgpuDeviceCreateRenderPipeline(ctx->device,&d);
    if (d.layout) wgpuPipelineLayoutRelease(d.layout);
  }
  wgpuShaderModuleRelease(module);
  return obj->compute || obj->render;
}

static inline bool gfx_make_group(GfxCommands *ctx,GfxObject *obj,const uint32_t *a) {
  GfxObject *p=&ctx->objects[a[0]%64];
  WGPUBindGroupDescriptor d=WGPU_BIND_GROUP_DESCRIPTOR_INIT;
  d.layout=p->compute ? wgpuComputePipelineGetBindGroupLayout(p->compute,0) :
                        wgpuRenderPipelineGetBindGroupLayout(p->render,a[5]&1);
  if (!d.layout) return false;
  WGPUBindGroupEntry entries[4];
  for (unsigned j=0;j<4 && a[j+1];j++) {
    GfxObject *r=&ctx->objects[a[j+1]%64];
    entries[j]=WGPU_BIND_GROUP_ENTRY_INIT;
    entries[j].binding=j;
    entries[j].buffer=r->buffer;
    if (p->dynamic) entries[j].size=p->windows[j];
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
  if (!ctx->device || !ctx->queue || (!ctx->validate && !ctx->stream) || !ops || !count || count>4096 ||
      (!payload && length) || (!shaders && n)) return false;
  bool offscreen=false,active_pass=false;
  unsigned queries=0;
  for (size_t i=0;i<count;i++) {
    unsigned code=ops[i].code;
    if (code==2 && ops[i].args[3]==0 && (ops[i].args[4]==4 || ops[i].args[4]==5) &&
        !wgpuDeviceHasFeature(ctx->device,WGPUFeatureName_TextureCompressionBC)) return false;
    if (code==8 || code==24 || code==13 || (!active_pass && (code==9 || code==12))) queries+=2;
    if (code==13 || code==14) active_pass=code==13;
    if (code==13) offscreen=ops[i].id!=0;
    if (code==14) offscreen=false;
    if (!output && !offscreen && (code==9 || code==12 || code==13)) return false;
  }
  if (ctx->timestamps && (!wgpuDeviceHasFeature(ctx->device,WGPUFeatureName_TimestampQuery) ||
      wgpuQuerySetGetType(ctx->timestamps)!=WGPUQueryType_Timestamp ||
      queries>wgpuQuerySetGetCount(ctx->timestamps))) return false;
  const uint32_t *end=ops[count-1].args;
  if ((end[0]||end[1]) && (end[0]!=ctx->width || end[1]!=ctx->height)) return false;
  if (ctx->stream) {
    if (!ctx->stream(ctx->slots,64,ops,count,payload,length,n)) return false;
  } else if (!ctx->validate(ctx->slots,64,ops,count,length,n)) return false;
  ctx->used=0;
  WGPUDevice device=ctx->device;
  WGPUCommandEncoder enc=NULL;
  WGPURenderPassEncoder active=NULL;
  uint32_t offsets[2]={0};
  const uint8_t *bytes=payload;
  for (size_t i=0;i<count-1;i++) {
    unsigned code=ops[i].code,k=ops[i].id%64;
    const uint32_t *a=ops[i].args;
    GfxObject *obj=&ctx->objects[k];
    switch (code) {
      case 1: {
        WGPUBufferDescriptor d=WGPU_BUFFER_DESCRIPTOR_INIT;
        d.size=a[0];
        const WGPUBufferUsage usage[]={WGPUBufferUsage_Storage,WGPUBufferUsage_Uniform,
                                       WGPUBufferUsage_Vertex,WGPUBufferUsage_Index,
                                       WGPUBufferUsage_Storage|WGPUBufferUsage_Indirect};
        d.usage=WGPUBufferUsage_CopyDst|WGPUBufferUsage_CopySrc|usage[a[1]];
        obj->buffer=wgpuDeviceCreateBuffer(device,&d);
        if (!obj->buffer) goto fail;
        break;
      }
      case 2: {
        WGPUTextureDescriptor d=WGPU_TEXTURE_DESCRIPTOR_INIT;
        d.dimension=WGPUTextureDimension_2D;
        const WGPUTextureFormat formats[]={WGPUTextureFormat_RGBA8Unorm,WGPUTextureFormat_BGRA8Unorm,
                                          WGPUTextureFormat_RGBA8UnormSrgb,WGPUTextureFormat_R8Unorm,
                                          WGPUTextureFormat_BC1RGBAUnorm,WGPUTextureFormat_BC1RGBAUnormSrgb,
                                          WGPUTextureFormat_RGBA16Float};
        d.format=a[3]==2?gfx_depth_format(a[2]):formats[a[4]&255];
        d.mipLevelCount=1+((a[4]>>8)&255);
        if (a[3]==4) d.sampleCount=4;
        if (a[3]==5) {
          d.format=WGPUTextureFormat_Depth24PlusStencil8;
          d.sampleCount=a[2];
        }
        d.size=(WGPUExtent3D){a[0],a[1],1+((a[4]>>16)&255)};
        d.usage=(a[3]==2 || a[4]==6)?WGPUTextureUsage_RenderAttachment|WGPUTextureUsage_TextureBinding:
          a[3]>=4?WGPUTextureUsage_RenderAttachment:WGPUTextureUsage_TextureBinding|
          (a[3]==3?WGPUTextureUsage_RenderAttachment|WGPUTextureUsage_CopySrc|WGPUTextureUsage_CopyDst:
           a[3]==1?WGPUTextureUsage_StorageBinding|WGPUTextureUsage_CopySrc:WGPUTextureUsage_CopyDst);
        obj->texture=wgpuDeviceCreateTexture(device,&d);
        if (!obj->texture) goto fail;
        WGPUTextureViewDescriptor view=WGPU_TEXTURE_VIEW_DESCRIPTOR_INIT;
        view.dimension=(a[4]>>24)==2?WGPUTextureViewDimension_Cube:
                       (a[4]>>24)==1?WGPUTextureViewDimension_2DArray:WGPUTextureViewDimension_2D;
        obj->view=wgpuTextureCreateView(obj->texture,&view);
        if (!obj->view) goto fail;
        if (a[3]) break;
        WGPUTexelCopyTextureInfo dest=WGPU_TEXEL_COPY_TEXTURE_INFO_INIT;
        dest.texture=obj->texture;
        WGPUTexelCopyBufferLayout layout=WGPU_TEXEL_COPY_BUFFER_LAYOUT_INIT;
        WGPUExtent3D extent=d.size;
        const uint8_t *src=bytes+a[2];
        for (unsigned level=0;level<d.mipLevelCount;level++) {
          dest.mipLevel=level;
          layout.bytesPerRow=(d.format==WGPUTextureFormat_R8Unorm?1:4)*extent.width;
          bool bc=(a[4]==4 || a[4]==5);
          if (bc) layout.bytesPerRow=extent.width/4*8;
          layout.rowsPerImage=bc?extent.height/4:extent.height;
          size_t size=(size_t)layout.bytesPerRow*layout.rowsPerImage*extent.depthOrArrayLayers;
          wgpuQueueWriteTexture(ctx->queue,&dest,src,size,&layout,&extent);
          src+=size;
          if (extent.width>1) extent.width/=2;
          if (extent.height>1) extent.height/=2;
        }
        break;
      }
      case 3: {
        WGPUSamplerDescriptor d=WGPU_SAMPLER_DESCRIPTOR_INIT;
        const WGPUCompareFunction comparisons[]={WGPUCompareFunction_Undefined,WGPUCompareFunction_Never,
          WGPUCompareFunction_Less,WGPUCompareFunction_Equal,WGPUCompareFunction_LessEqual,WGPUCompareFunction_Greater,
          WGPUCompareFunction_NotEqual,WGPUCompareFunction_GreaterEqual,WGPUCompareFunction_Always};
        d.compare=comparisons[a[2]];
        d.magFilter=d.minFilter=a[0]?WGPUFilterMode_Linear:WGPUFilterMode_Nearest;
        d.addressModeU=d.addressModeV=a[1]?WGPUAddressMode_Repeat:WGPUAddressMode_ClampToEdge;
        obj->sampler=wgpuDeviceCreateSampler(device,&d);
        if (!obj->sampler) goto fail;
        break;
      }
      case 4: case 5:
        if (!gfx_make_pipeline(ctx,obj,shaders[a[0]],code==4,a,ops[i].id)) goto fail;
        break;
      case 6:
        if (!gfx_make_group(ctx,obj,a)) goto fail;
        break;
      case 7:
        wgpuQueueWriteBuffer(ctx->queue,obj->buffer,a[0],bytes+a[1],a[2]);
        continue;
      case 13:
        if (!enc) enc=wgpuDeviceCreateCommandEncoder(device,NULL);
        if (!enc || !(active=gfx_begin_render(ctx,enc,output,&ops[i]))) goto fail;
        offsets[0]=offsets[1]=0;
        continue;
      case 14:
        wgpuRenderPassEncoderEnd(active);
        wgpuRenderPassEncoderRelease(active);
        active=NULL;
        continue;
      case 15:
        wgpuRenderPassEncoderSetViewport(active,a[0],a[1],a[2],a[3],0,1);
        continue;
      case 16:
        wgpuRenderPassEncoderSetScissorRect(active,a[0],a[1],a[2],a[3]);
        continue;
      case 17:
        offsets[0]=ops[i].id;
        offsets[1]=a[0];
        continue;
      case 20: wgpuRenderPassEncoderSetStencilReference(active,ops[i].id); continue;
      case 21: {
        if (!enc) enc=wgpuDeviceCreateCommandEncoder(device,NULL);
        if (!enc) goto fail;
        WGPUTexelCopyTextureInfo src=WGPU_TEXEL_COPY_TEXTURE_INFO_INIT;
        WGPUTexelCopyTextureInfo dst=WGPU_TEXEL_COPY_TEXTURE_INFO_INIT;
        src.texture=obj->texture;
        dst.texture=ctx->objects[a[0]%64].texture;
        WGPUExtent3D extent={ctx->slots[k].args[0],ctx->slots[k].args[1],1};
        wgpuCommandEncoderCopyTextureToTexture(enc,&src,&dst,&extent);
        continue;
      }
      case 18: case 19:
        if (!enc) enc=wgpuDeviceCreateCommandEncoder(device,NULL);
        if (!enc) goto fail;
        if (code==18) wgpuCommandEncoderClearBuffer(enc,obj->buffer,a[0],a[1]);
        else wgpuCommandEncoderCopyBufferToBuffer(enc,obj->buffer,a[0],ctx->objects[a[2]%64].buffer,a[3],a[1]);
        continue;
      case 8: case 9: case 12: case 22: case 23: case 24: {
        if (!enc) enc=wgpuDeviceCreateCommandEncoder(device,NULL);
        if (!enc) goto fail;
        GfxObject *p=&ctx->objects[ctx->slots[k].args[0]%64];
        if (code==8 || code==24) {
          WGPUComputePassDescriptor d=WGPU_COMPUTE_PASS_DESCRIPTOR_INIT;
          WGPUPassTimestampWrites stamp=WGPU_PASS_TIMESTAMP_WRITES_INIT;
          d.timestampWrites=gfx_stamp(ctx,&stamp);
          WGPUComputePassEncoder pass=wgpuCommandEncoderBeginComputePass(enc,&d);
          if (!pass) goto fail;
          wgpuComputePassEncoderSetPipeline(pass,p->compute);
          wgpuComputePassEncoderSetBindGroup(pass,0,obj->group,0,NULL);
          if (code==24) wgpuComputePassEncoderDispatchWorkgroupsIndirect(pass,ctx->objects[a[4]%64].buffer,a[5]);
          else wgpuComputePassEncoderDispatchWorkgroups(pass,a[0],a[1],a[2]);
          wgpuComputePassEncoderEnd(pass);
          wgpuComputePassEncoderRelease(pass);
        } else {
          gfx_Command implicit={.args={0,code==12?a[2]:0,32,code==12?255:a[2],0,0x3f800000}};
          WGPURenderPassEncoder pass=active?active:gfx_begin_render(ctx,enc,output,&implicit);
          if (!pass) goto fail;
          wgpuRenderPassEncoderSetPipeline(pass,p->render);
          wgpuRenderPassEncoderSetBindGroup(pass,0,obj->group,p->dynamic,p->dynamic?offsets:NULL);
          if (code==12 || code==23) {
            if (a[3]) wgpuRenderPassEncoderSetBindGroup(pass,1,ctx->objects[a[3]%64].group,0,NULL);
            wgpuRenderPassEncoderSetVertexBuffer(pass,0,ctx->objects[a[0]%64].buffer,0,WGPU_WHOLE_SIZE);
            wgpuRenderPassEncoderSetIndexBuffer(pass,ctx->objects[a[1]%64].buffer,WGPUIndexFormat_Uint32,0,WGPU_WHOLE_SIZE);
            if (code==23) wgpuRenderPassEncoderDrawIndexedIndirect(pass,ctx->objects[a[4]%64].buffer,a[5]);
            else wgpuRenderPassEncoderDrawIndexed(pass,a[4],a[5],0,0,0);
          } else if (code==22) wgpuRenderPassEncoderDrawIndirect(pass,ctx->objects[a[4]%64].buffer,a[5]);
          else wgpuRenderPassEncoderDraw(pass,a[0],a[1],0,0);
          if (!active) {
            wgpuRenderPassEncoderEnd(pass);
            wgpuRenderPassEncoderRelease(pass);
          }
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
  if (active) wgpuRenderPassEncoderRelease(active);
  if (enc) wgpuCommandEncoderRelease(enc);
  gfx_commands_close(ctx);
  return false;
}

// Borrow only through the next mutation. Requires a stored render result.
static inline WGPUTexture gfx_color_source(const GfxCommands *ctx,uint32_t id) {
  const gfx_Command *slot=&ctx->slots[id%64];
  if (slot->id!=id || slot->code!=2 || slot->args[3]!=3 || slot->args[4]!=0 || !slot->args[5]) return NULL;
  return ctx->objects[id%64].texture;
}

// Borrow only through the next mutation. Requires a prior compute write.
static inline WGPUTexture gfx_storage_source(const GfxCommands *ctx,uint32_t id) {
  const gfx_Command *slot=&ctx->slots[id%64];
  if (slot->id!=id || slot->code!=2 || slot->args[3]!=1 || !slot->args[5]) return NULL;
  return ctx->objects[id%64].texture;
}

// A stale handle cannot borrow a replacement allocation in the same slot.
static inline WGPUBuffer gfx_buffer_source(const GfxCommands *ctx,uint32_t id) {
  const gfx_Command *slot=&ctx->slots[id%64];
  return slot->code==1 && slot->id==id?ctx->objects[id%64].buffer:NULL;
}

// One validation scope around a submission. The boolean reports synchronous
// acceptance only. Keep callback data alive through completion and discard
// the context after a driver error. The scope is popped even on rejection.
static inline bool gfx_issue_scoped(GfxCommands *ctx,const gfx_Command *ops,size_t count,
    const void *payload,uint32_t length,const WGPUStringView *shaders,uint32_t n,WGPUTextureView output,
    WGPUPopErrorScopeCallbackInfo callback) {
  if (!ctx->device || !callback.callback) return false;
  WGPUDevice device=ctx->device;
  wgpuDevicePushErrorScope(device,WGPUErrorFilter_Validation);
  bool accepted=gfx_issue(ctx,ops,count,payload,length,shaders,n,output);
  wgpuDevicePopErrorScope(device,callback);
  return accepted;
}
