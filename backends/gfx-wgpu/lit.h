#pragma once
#include <string.h>
#include <math.h>
#include <webgpu/wgpu.h>

typedef enum { LitRGBA8, LitSRGB8, LitBGRA8 } LitFormat;
typedef enum { LitNearest, LitLinear } LitFilter;
typedef enum { LitClamp, LitRepeat } LitAddress;
typedef enum { LitTwoSided, LitBack, LitFront } LitCull;
typedef enum { LitOver, LitAdd } LitBlend;

typedef struct {
  const void *rgba;
  uint32_t width, height;
  size_t bytes;
} LitMap;

static inline const char *lit_surface_limits(const WGPULimits *l) {
  if (!l) return "missing device limits";
  if (l->maxBindingsPerBindGroup<13) return "maxBindingsPerBindGroup < 13";
  if (l->maxSampledTexturesPerShaderStage<5) return "maxSampledTexturesPerShaderStage < 5";
  if (l->maxSamplersPerShaderStage<1) return "maxSamplersPerShaderStage < 1";
  if (l->maxUniformBufferBindingSize<3232) return "maxUniformBufferBindingSize < 3232";
  if (l->maxStorageBuffersPerShaderStage<5) return "maxStorageBuffersPerShaderStage < 5";
  if (l->maxComputeInvocationsPerWorkgroup<64) return "maxComputeInvocationsPerWorkgroup < 64";
  if (l->maxComputeWorkgroupSizeX<64) return "maxComputeWorkgroupSizeX < 64";
  return NULL;
}

static inline const char *lit_full_limits(const WGPULimits *l) {
  const char *missing=lit_surface_limits(l);
  if (missing) return missing;
  if (l->maxBindingsPerBindGroup<14) return "maxBindingsPerBindGroup < 14";
  if (l->maxUniformBuffersPerShaderStage<2) return "maxUniformBuffersPerShaderStage < 2";
  if (l->maxUniformBufferBindingSize<11520) return "maxUniformBufferBindingSize < 11520";
  if (l->maxBufferSize<11520) return "maxBufferSize < 11520";
  return NULL;
}

typedef struct {
  const void *rgba;
  uint32_t width, height;
  size_t bytes;
  LitFormat format;
  LitFilter filter;
  LitAddress address;
  LitCull cull;
  LitBlend blend;
  bool smooth, overlay, coverage, frames;
  const void *normal;
  uint32_t normal_width, normal_height;
  size_t normal_bytes;
  // Optional linear G roughness / B metallic and sRGB emission. Zero means white.
  LitMap metallic_roughness, emissive;
  bool spot_shadow; // reserve a second shadow tile
  bool full_lights; // reserve a 240-row fragment uniform
  bool cutouts; // per-range alpha tests, optional second shadow tile
} LitAtlas;

typedef struct {
  size_t initial, frame, readback;
} LitBudget;

static inline bool lit_readback_allowed(LitBudget limits, uint32_t w, uint32_t h) {
  return w && h && (uint64_t)w*h <= limits.readback/4;
}

// Split recording allows profiling or reusing a completed pose. Upload and
// submit before overwriting the slot. The caller owns ordering between stages.
typedef struct { uint32_t instances, strips; bool shadows; uint32_t parts, ends[8];
  // Optional shared-vertex index LOD. The first fine_instances use the
  // prefix, the remainder use the suffix in both camera and shadow passes.
  uint32_t fine_indices, fine_instances;
  // When nonzero, instances counts local poses and placed counts actors.
  uint32_t placed;
  float sky[4]; // opaque clear if alpha is one
  bool spot;
  bool fine_shadows; // optionally keep the complete fine prefix for all casters
} LitDraw;

// Owns GPU resources. Caller borrows the output attachment and decides when
// to finish and submit the encoder. The ABI is packages/gfx/lit.blood.
typedef struct {
  WGPURenderPipeline sun, color, translucent;
  WGPUBindGroup particles;
  WGPUSampler sampler;
  bool smooth, coverage, frames, cutouts;
  WGPUQuerySet timestamps; // borrowed, optional six pass-boundary queries
  WGPUComputePipeline skin;
  WGPUBindGroup caster, surface, deform;
  WGPUBuffer rows, palette, offsets, coefficients;
  uint32_t spot_tile;
  uint32_t targets;
  uint32_t joints;
  WGPUTextureView shadow, depth, atlas, normal, metallic_roughness, emissive;
  LitDraw retained;
  bool can_redraw;
  WGPUQueue upload_queue; // borrowed with owner
  WGPUDevice owner; // borrowed for the lifetime of the pass
  size_t initial_bytes, frame_bytes, frame_limit;
  WGPUBuffer constants, vertices, indices, additional;
  uint32_t stride, capacity, count, tail, receivers;
} LitPass;

static void lit_close(LitPass *p) {
  if (p->particles) wgpuBindGroupRelease(p->particles);
  if (p->translucent) wgpuRenderPipelineRelease(p->translucent);
  if (p->sampler) wgpuSamplerRelease(p->sampler);
  if (p->deform) wgpuBindGroupRelease(p->deform);
  if (p->skin) wgpuComputePipelineRelease(p->skin);
  if (p->rows) wgpuBufferRelease(p->rows);
  if (p->offsets) wgpuBufferRelease(p->offsets);
  if (p->coefficients) wgpuBufferRelease(p->coefficients);
  if (p->palette) wgpuBufferRelease(p->palette);
  if (p->surface) wgpuBindGroupRelease(p->surface);
  if (p->caster) wgpuBindGroupRelease(p->caster);
  if (p->sun) wgpuRenderPipelineRelease(p->sun);
  if (p->color) wgpuRenderPipelineRelease(p->color);
  if (p->metallic_roughness) wgpuTextureViewRelease(p->metallic_roughness);
  if (p->emissive) wgpuTextureViewRelease(p->emissive);
  if (p->normal) wgpuTextureViewRelease(p->normal);
  if (p->atlas) wgpuTextureViewRelease(p->atlas);
  if (p->depth) wgpuTextureViewRelease(p->depth);
  if (p->shadow) wgpuTextureViewRelease(p->shadow);
  if (p->additional) wgpuBufferRelease(p->additional);
  if (p->constants) wgpuBufferRelease(p->constants);
  if (p->vertices) wgpuBufferRelease(p->vertices);
  if (p->indices) wgpuBufferRelease(p->indices);
  *p = (LitPass){0};
}

#include "resources.h"

static inline bool lit_resize(LitPass *p,WGPUDevice device,uint32_t width,uint32_t height) {
  if (!p || !device || device!=p->owner || !p->depth || !width || !height) return false;
  WGPULimits limits=WGPU_LIMITS_INIT;
  if (wgpuDeviceGetLimits(device,&limits)!=WGPUStatus_Success ||
      width>limits.maxTextureDimension2D || height>limits.maxTextureDimension2D) return false;
  WGPUTextureView next=lit_depth(device,width,height,false);
  if (!next) return false;
  wgpuTextureViewRelease(p->depth);
  p->depth=next;
  p->can_redraw=false;
  return true;
}

static WGPUBindGroup lit_bind(WGPUDevice device, LitPass *p, bool shadow) {
  WGPUBindGroupEntry entries[] = {
    WGPU_BIND_GROUP_ENTRY_INIT,
    WGPU_BIND_GROUP_ENTRY_INIT, WGPU_BIND_GROUP_ENTRY_INIT, WGPU_BIND_GROUP_ENTRY_INIT, WGPU_BIND_GROUP_ENTRY_INIT,
    WGPU_BIND_GROUP_ENTRY_INIT, WGPU_BIND_GROUP_ENTRY_INIT, WGPU_BIND_GROUP_ENTRY_INIT, WGPU_BIND_GROUP_ENTRY_INIT
  };
  entries[0].binding = 0;
  entries[0].buffer = p->constants;
  entries[1].binding = 1;
  entries[1].buffer = p->vertices;
  entries[2].binding = 2;
  entries[2].textureView = p->shadow;
  entries[3].binding = 6;
  entries[3].textureView = p->atlas;
  entries[4].binding = 7;
  entries[4].sampler = p->sampler;
  entries[5].binding = 10;
  entries[5].textureView = p->normal;
  entries[6].binding = 11;
  entries[6].textureView = p->metallic_roughness;
  entries[7].binding = 12;
  entries[7].textureView = p->emissive;
  entries[8].binding = 13;
  entries[8].buffer = p->additional;
  WGPUBindGroupDescriptor bg = WGPU_BIND_GROUP_DESCRIPTOR_INIT;
  bg.layout = wgpuRenderPipelineGetBindGroupLayout(shadow ? p->sun : p->color, 0);
  if (!bg.layout) return NULL;
  bg.entryCount = shadow ? 2 : p->additional ? 9 : p->normal ? 8 : 5;
  if (shadow && p->cutouts) {
    entries[2]=entries[3];
    entries[3]=entries[4];
    bg.entryCount=4;
  }
  bg.entries = entries;
  WGPUBindGroup group = wgpuDeviceCreateBindGroup(device, &bg);
  wgpuBindGroupLayoutRelease(bg.layout);
  return group;
}

static bool lit_compute(WGPUDevice device, WGPUQueue queue, LitPass *p,
                        WGPUShaderModule module, const void *bind, uint32_t joints) {
  WGPUComputePipelineDescriptor d = WGPU_COMPUTE_PIPELINE_DESCRIPTOR_INIT;
  d.compute.module = module;
  d.compute.entryPoint = (WGPUStringView){p->targets ? "morph_skin" : "skin", WGPU_STRLEN};
  p->skin = wgpuDeviceCreateComputePipeline(device, &d);
  p->rows = lit_buffer(device, 48ull*p->stride, WGPUBufferUsage_Storage);
  p->palette = lit_buffer(device, 48ull*p->capacity*joints, WGPUBufferUsage_Storage);
  if (!p->skin || !p->rows || !p->palette) return false;
  wgpuQueueWriteBuffer(queue, p->rows, 0, bind, 48ull*p->stride);
  WGPUBindGroupEntry entries[] = { WGPU_BIND_GROUP_ENTRY_INIT, WGPU_BIND_GROUP_ENTRY_INIT,
                                  WGPU_BIND_GROUP_ENTRY_INIT, WGPU_BIND_GROUP_ENTRY_INIT,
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
  if (p->targets) {
    entries[4].binding = 8;
    entries[4].buffer = p->offsets;
    entries[5].binding = 9;
    entries[5].buffer = p->coefficients;
  }
  group.entryCount = p->targets ? 6 : 4;
  group.entries = entries;
  p->deform = wgpuDeviceCreateBindGroup(device, &group);
  wgpuBindGroupLayoutRelease(group.layout);
  return p->deform != NULL;
}

static WGPUTextureView lit_map_upload(WGPUDevice device,WGPUQueue queue,LitMap map,WGPUTextureFormat format) {
  WGPUTextureDescriptor td=WGPU_TEXTURE_DESCRIPTOR_INIT;
  td.size=(WGPUExtent3D){map.width,map.height,1};
  td.format=format;
  td.usage=WGPUTextureUsage_TextureBinding | WGPUTextureUsage_CopyDst;
  WGPUTexture tex=wgpuDeviceCreateTexture(device,&td);
  if (!tex) return NULL;
  WGPUTexelCopyTextureInfo dest=WGPU_TEXEL_COPY_TEXTURE_INFO_INIT;
  dest.texture=tex;
  WGPUTexelCopyBufferLayout layout=WGPU_TEXEL_COPY_BUFFER_LAYOUT_INIT;
  layout.bytesPerRow=map.width*4;
  wgpuQueueWriteTexture(queue,&dest,map.rgba,map.bytes,&layout,&td.size);
  WGPUTextureView view=wgpuTextureCreateView(tex,NULL);
  wgpuTextureRelease(tex);
  return view;
}

// indices contains count shared caster indices followed by tail receiver indices.
// Each receiver index is relative to the end of a single instance.
static LitPass lit_morph_open(WGPUDevice device, WGPUQueue queue, WGPUTextureFormat format,
                        uint32_t w, uint32_t h, const uint32_t *indices, uint32_t count,
                        uint32_t tail, uint32_t stride, uint32_t capacity, uint32_t receivers,
                        uint32_t shadow_size, const void *bind, size_t bind_bytes, uint32_t joints,
                        LitAtlas atlas, LitBudget limits, const float *offsets, size_t floats) {
  LitPass p = {0};
  if ((unsigned)atlas.format > LitBGRA8 || (unsigned)atlas.filter > LitLinear ||
      (unsigned)atlas.address > LitRepeat || (unsigned)atlas.cull > LitFront ||
      (unsigned)atlas.blend > LitAdd || (atlas.frames && !floats) || (atlas.smooth && !joints)) return p;
  if (shadow_size < 256 || shadow_size > 2048 || (shadow_size & (shadow_size-1))) return p;
  if (joints && (!bind || joints > 64 || bind_bytes != 48ull*stride ||
      bind_bytes > (128ull<<20) || 48ull*capacity*joints > (128ull<<20) ||
      (uint64_t)stride*capacity > 65535*64)) return p;
  if (!w || !h || !stride || !capacity || !indices || !count || count%3 || tail%3 ||
      count > UINT32_MAX - tail || (uint64_t)stride*capacity*(atlas.frames ? 3 : atlas.smooth ? 2 : 1) + receivers > (1u<<23)) return p;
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
      if (atlas.smooth && j<3) ids[j] &= 65535;
      if (ids[j] >= joints || !(weights[j] >= 0 && weights[j] <= 1)) return p;
      total += weights[j];
    }
    if (fabs(total-1) > 0.0001) return p;
  }
  for (uint32_t i=0; i<count; ++i) if (indices[i] >= stride) return p;
  for (uint32_t i=count; i<count+tail; ++i)
    if (indices[i] < stride || indices[i] >= stride+receivers) return p;
  if (!atlas.rgba || !atlas.width || !atlas.height || atlas.width > 8192 || atlas.height > 8192 ||
      atlas.bytes != 4ull*atlas.width*atlas.height) return p;
  WGPULimits l = WGPU_LIMITS_INIT;
  if (floats) {
    uint64_t prefix = atlas.frames ? 7ull*stride : 0;
    uint64_t step = (atlas.frames ? 9ull : 3ull)*stride;
    if (!offsets || !joints || atlas.smooth || floats <= prefix || floats > (128ull<<20)/4 ||
        (floats-prefix)%step) return p;
    uint64_t targets = (floats-prefix)/step;
    if (targets>256 || targets*stride>4194304 ||
        wgpuDeviceGetLimits(device,&l)!=WGPUStatus_Success ||
        l.maxStorageBuffersPerShaderStage<5 || l.maxBindingsPerBindGroup<10 ||
        floats*4>l.maxStorageBufferBindingSize || capacity*targets*4>(128ull<<20) ||
        capacity*targets*4>l.maxStorageBufferBindingSize) return p;
    for (size_t i=0;i<floats;i++) if (!isfinite(offsets[i])) return p;
    for (size_t i=6;i<prefix;i+=7) if (fabsf(offsets[i])!=1) return p;
  }
  if (atlas.cutouts && (!atlas.normal || atlas.full_lights)) return p;
  p.cutouts=atlas.cutouts;
  if (atlas.full_lights && (!atlas.normal || lit_full_limits(&l))) return p;
  if (atlas.spot_shadow) {
    if (!atlas.normal || shadow_size*2>l.maxTextureDimension2D) return p;
    p.spot_tile=shadow_size;
  }
  uint32_t white=UINT32_MAX;
  LitMap maps[]={{atlas.normal,atlas.normal_width,atlas.normal_height,atlas.normal_bytes},
                 atlas.metallic_roughness,atlas.emissive};
  size_t initial = 4*floats + 4ull*(count+tail) + atlas.bytes + (joints ? bind_bytes : 0);
  if (atlas.normal && (!atlas.frames || atlas.coverage || atlas.format!=LitSRGB8 || count>16777216 ||
      (format!=WGPUTextureFormat_RGBA8Unorm && format!=WGPUTextureFormat_BGRA8Unorm) ||
      lit_surface_limits(&l) ||
      atlas.width>l.maxTextureDimension2D || atlas.height>l.maxTextureDimension2D)) return p;
  for (unsigned i=0;i<3;i++) {
    LitMap m=maps[i];
    if (!m.rgba) {
      if (m.width || m.height || m.bytes) return p;
      if (!atlas.normal) continue;
      m=maps[i]=(LitMap){&white,1,1,4};
    }
    if (!atlas.normal || !m.width || !m.height || m.width>l.maxTextureDimension2D ||
        m.height>l.maxTextureDimension2D || m.bytes!=4ull*m.width*m.height ||
        m.bytes>SIZE_MAX-initial) return p;
    initial+=m.bytes;
  }
  if (initial > limits.initial) return p;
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
  pd.primitive.cullMode = atlas.cull == LitBack ? WGPUCullMode_Back :
                          atlas.cull == LitFront ? WGPUCullMode_Front : WGPUCullMode_None;
  pd.vertex.module = module;
  WGPUFragmentState mask = WGPU_FRAGMENT_STATE_INIT;
  if (atlas.cutouts) {
    mask.module=module;
    mask.entryPoint=(WGPUStringView){"mask_depth", WGPU_STRLEN};
    pd.fragment=&mask;
  }
  pd.vertex.entryPoint = (WGPUStringView){atlas.cutouts ? "mask_caster" : "caster", WGPU_STRLEN};
  p.sun = wgpuDeviceCreateRenderPipeline(device, &pd);
  WGPUColorTargetState output = WGPU_COLOR_TARGET_STATE_INIT;
  output.format = format;
  WGPUFragmentState fs = WGPU_FRAGMENT_STATE_INIT;
  fs.module = module;
  fs.entryPoint = (WGPUStringView){atlas.full_lights ? "paint_full" : atlas.normal ? "paint" : "shade", WGPU_STRLEN};
  fs.targetCount = 1;
  fs.targets = &output;
  pd.vertex.entryPoint = (WGPUStringView){"surface", WGPU_STRLEN};
  pd.fragment = &fs;
  WGPUConstantEntry diagnostic = WGPU_CONSTANT_ENTRY_INIT;
  WGPUBlendState additive = WGPU_BLEND_STATE_INIT;
  if (atlas.coverage) {
    p.coverage = true;
    diagnostic.key = (WGPUStringView){"coverage", WGPU_STRLEN};
    diagnostic.value = 1;
    fs.constants = &diagnostic;
    fs.constantCount = 1;
    additive.color.srcFactor = additive.color.dstFactor = WGPUBlendFactor_One;
    output.blend = &additive;
    ds.depthCompare = WGPUCompareFunction_Always;
    ds.depthWriteEnabled = WGPUOptionalBool_False;
  }
  p.color = wgpuDeviceCreateRenderPipeline(device, &pd);
  fs.constantCount = 0;
  fs.constants = NULL;
  p.smooth = atlas.smooth;
  if (p.smooth) {
    pd.primitive.cullMode = WGPUCullMode_None;
    ds.depthWriteEnabled = WGPUOptionalBool_False;
    ds.depthCompare = atlas.overlay ? WGPUCompareFunction_Always : WGPUCompareFunction_LessEqual;
    WGPUBlendState blend = WGPU_BLEND_STATE_INIT;
    blend.color.srcFactor = blend.alpha.srcFactor = WGPUBlendFactor_One;
    blend.color.dstFactor = atlas.blend == LitAdd ? WGPUBlendFactor_One : WGPUBlendFactor_OneMinusSrcAlpha;
    blend.alpha.dstFactor = WGPUBlendFactor_OneMinusSrcAlpha;
    output.blend = &blend;
    pd.vertex.entryPoint = (WGPUStringView){"streak", WGPU_STRLEN};
    fs.entryPoint = (WGPUStringView){"glow", WGPU_STRLEN};
    p.translucent = wgpuDeviceCreateRenderPipeline(device, &pd);
  }
  p.stride = stride;
  p.capacity = capacity;
  p.joints = joints;
  p.frames = atlas.frames;
  p.targets = p.frames ? (floats-7ull*stride)/(9ull*stride) : floats/(3ull*stride);
  if (p.targets) {
    p.offsets = lit_buffer(device, floats*4, WGPUBufferUsage_Storage);
    p.coefficients = lit_buffer(device, 4ull*capacity*p.targets, WGPUBufferUsage_Storage);
    if (!p.offsets || !p.coefficients) {
      wgpuShaderModuleRelease(module);
      lit_close(&p);
      return p;
    }
    wgpuQueueWriteBuffer(queue,p.offsets,0,offsets,floats*4);
  }
  p.shadow = lit_depth(device, shadow_size+p.spot_tile, shadow_size, true);
  p.depth = lit_depth(device, w, h, false);
  p.vertices = lit_buffer(device, 16ull*(stride*capacity*(p.frames ? 3 : p.smooth ? 2 : 1) + receivers), WGPUBufferUsage_Storage | WGPUBufferUsage_CopySrc);
  if (atlas.full_lights) p.additional=lit_buffer(device,11520,WGPUBufferUsage_Uniform);
  p.constants = lit_buffer(device, 3232, WGPUBufferUsage_Uniform);
  p.indices = lit_buffer(device, 4ull*(count+tail), WGPUBufferUsage_Index);
  WGPUTextureFormat base_format = atlas.format == LitSRGB8 ? WGPUTextureFormat_RGBA8UnormSrgb :
              atlas.format == LitBGRA8 ? WGPUTextureFormat_BGRA8Unorm : WGPUTextureFormat_RGBA8Unorm;
  WGPUSamplerDescriptor sd = WGPU_SAMPLER_DESCRIPTOR_INIT;
  sd.minFilter = sd.magFilter = atlas.filter == LitLinear ? WGPUFilterMode_Linear : WGPUFilterMode_Nearest;
  sd.addressModeU = sd.addressModeV = atlas.address == LitRepeat ? WGPUAddressMode_Repeat : WGPUAddressMode_ClampToEdge;
  p.sampler = wgpuDeviceCreateSampler(device, &sd);
  if (p.translucent) {
    WGPUBindGroupEntry entry = WGPU_BIND_GROUP_ENTRY_INIT;
    entry.binding = 0;
    entry.buffer = p.constants;
    WGPUBindGroupDescriptor bg = WGPU_BIND_GROUP_DESCRIPTOR_INIT;
    bg.layout = wgpuRenderPipelineGetBindGroupLayout(p.translucent, 0);
    bg.entryCount = 1;
    bg.entries = &entry;
    if (bg.layout) {
      p.particles = wgpuDeviceCreateBindGroup(device, &bg);
      wgpuBindGroupLayoutRelease(bg.layout);
    }
  }
  p.atlas=lit_map_upload(device,queue,(LitMap){atlas.rgba,atlas.width,atlas.height,atlas.bytes},base_format);
  if (atlas.normal) {
    p.normal=lit_map_upload(device,queue,maps[0],WGPUTextureFormat_RGBA8Unorm);
    p.metallic_roughness=lit_map_upload(device,queue,maps[1],WGPUTextureFormat_RGBA8Unorm);
    p.emissive=lit_map_upload(device,queue,maps[2],WGPUTextureFormat_RGBA8UnormSrgb);
  }
  p.owner=device;
  p.upload_queue=queue;
  p.initial_bytes = initial;
  p.frame_limit = limits.frame;
  if ((!atlas.full_lights || p.additional) && (!atlas.normal || (p.normal && p.metallic_roughness && p.emissive)) && p.sampler && p.atlas && p.shadow && p.depth && p.sun && p.color && p.vertices && p.constants && p.indices) {
    p.caster = lit_bind(device, &p, true);
    p.surface = lit_bind(device, &p, false);
  }
  bool ready = (!p.smooth || p.particles) && p.caster && p.surface &&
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

static inline LitPass lit_material_open(WGPUDevice device, WGPUQueue queue, WGPUTextureFormat format,
                        uint32_t w, uint32_t h, const uint32_t *indices, uint32_t count,
                        uint32_t tail, uint32_t stride, uint32_t capacity, uint32_t receivers,
                        uint32_t shadow_size, const void *bind, size_t bind_bytes, uint32_t joints,
                        LitAtlas atlas, LitBudget limits) {
  return lit_morph_open(device,queue,format,w,h,indices,count,tail,stride,capacity,receivers,
                        shadow_size,bind,bind_bytes,joints,atlas,limits,NULL,0);
}

static inline LitPass lit_open(WGPUDevice device, WGPUQueue queue, WGPUTextureFormat format,
                        uint32_t w, uint32_t h, const uint32_t *indices, uint32_t count,
                        uint32_t tail, uint32_t stride, uint32_t capacity, uint32_t receivers,
                        uint32_t shadow_size, const void *bind, size_t bind_bytes, uint32_t joints) {
  uint32_t white = UINT32_MAX;
  return lit_material_open(device, queue, format, w, h, indices, count, tail, stride, capacity,
      receivers, shadow_size, bind, bind_bytes, joints, (LitAtlas){&white,1,1,4},
      (LitBudget){SIZE_MAX,SIZE_MAX,0});
}

static bool lit_light_rows(const unsigned char *src,unsigned count) {
  for (unsigned i=0;i<(unsigned)count;i++) {
    float q[12];
    memcpy(q,src+48*i,sizeof q);
    for (unsigned j=0;j<12;j++) if (!isfinite(q[j]) || fabsf(q[j])>65504) return false;
    for (unsigned j=3;j<=6;j++) if (q[j]<0) return false;
    float norm=q[8]*q[8]+q[9]*q[9]+q[10]*q[10];
    if (fabsf(norm-1.f)>0.0001f || q[7]<=0 || q[7]>1 ||
        (q[11]!=-1 && (q[11]<0 || q[11]>=q[7]))) return false;
  }
  return true;
}

static bool lit_upload_morph(LitPass *p, WGPUQueue queue, LitDraw *draw, const void *constants, size_t bytes,
                       const void *vertices, size_t vertex_bytes,
                       const void *palette, size_t palette_bytes, const float *weights, size_t floats) {
  if (!p->surface || !draw || !constants || bytes < 112 || !vertices) return false;
  float mode;
  memcpy(&mode, (const unsigned char *)constants+92, 4);
  uint32_t strips = 0;
  LitDraw pending={0};
  size_t extra=0;
  if (p->normal) {
    const unsigned char *src=constants;
    bool groups=mode==9 || mode==10 || mode==11 || mode==12;
    bool full=mode==13 || mode==14 || mode==15 || mode==16;
    bool masked_spot=p->cutouts && mode==7.5f;
    pending.spot=masked_spot || mode==7 || mode==8 || mode==11 || mode==12 || mode==15 || mode==16;
    bool lamps=mode==5 || mode==6 || groups || full || pending.spot;
    if (p->cutouts) {
      if ((!masked_spot && mode!=3.5f) || bytes!=(masked_spot ? 1440 : 608)) return false;
      float alpha[16];
      memcpy(alpha,src+bytes-sizeof alpha,sizeof alpha);
      for (unsigned i=0;i<16;i++)
        if (!isfinite(alpha[i]) || alpha[i]<0 || (i<8 && alpha[i]>1)) return false;
    } else if ((mode!=3 && mode!=4 && !lamps) || bytes<160) return false;
    if (lamps) {
      float count;
      memcpy(&count,src+136,4);
      if (!(count>=0 && count<=(full ? 256 : 16)) || (unsigned)count!=count) return false;
      if (full) {
        if (!p->additional) return false;
        if (count>16) {
          extra=48*((unsigned)count-16);
          count=16;
        }
        if (bytes!=1376+extra || !lit_light_rows(src+1376,extra/48)) return false;
      } else if (bytes!=(groups ? 2944 : masked_spot ? 1440 : pending.spot ? 1376 : 592+48*(unsigned)count)) return false;
      float slot=0;
      if (pending.spot) {
        float config[4],outer;
        memcpy(&slot,src+140,4);
        if (!p->spot_tile || !(slot>=0 && slot<count) || (unsigned)slot!=slot) return false;
        memcpy(config,src+1360,16);
        memcpy(&outer,src+592+48*(unsigned)slot+44,4);
        if (!(outer>=0.05f && outer<=0.9999f && config[0]>=0.001f && config[1]>config[0] &&
              config[1]<=65504 && config[2]>=0 && config[2]<config[0] && (config[3]==0 || config[3]==1))) return false;
      }
      if (!lit_light_rows(src+592,(unsigned)count)) return false;
      if (groups) {
        float meta[4];
        uint32_t parts;
        memcpy(meta,src+1376,16);
        memcpy(&parts,src+156,4);
        if (!parts || parts>8) return false;
        unsigned used=0;
        for (unsigned j=0;j<2;j++) {
          float mask=meta[2*j],n=meta[2*j+1];
          if (!(mask>=0 && mask<(1u<<parts) && n>=0 && n<=16) || mask!=(unsigned)mask ||
              n!=(unsigned)n || (!mask && (!j || n)) || (used&(unsigned)mask)) return false;
          used|=(unsigned)mask;
          const unsigned char *rows=src+1408+768*j;
          if (!lit_light_rows(rows,(unsigned)n)) return false;
          if (mask && pending.spot && (slot>=n ||
              memcmp(rows+48*(unsigned)slot,src+592+48*(unsigned)slot,48))) return false;
        }
      }
    }
    if (mode==4 || mode==6 || mode==8 || mode==10 || mode==12 || mode==14 || mode==16) {
      if (!lamps && bytes!=592) return false;
      float fog[12];
      memcpy(fog,src+544,sizeof fog);
      for (unsigned i=0;i<12;i++)
        if (!isfinite(fog[i]) || fog[i]<(i==2 ? -65504.f : 0.f) ||
            fog[i]>(i>=7 ? 1.f : 65504.f)) return false;
      if (fog[11]!=1.f) return false;
      memcpy(pending.sky,fog+8,sizeof pending.sky);
    }
    float axis[4],light[11];
    memcpy(axis,src+64,sizeof axis);
    memcpy(light,src+112,sizeof light);
    float power=axis[0]*axis[0]+axis[1]*axis[1]+axis[2]*axis[2];
    if (!(power>0 && isfinite(power) && axis[3]>0 && isfinite(axis[3])) ||
        !light[3] || light[3]>64 || light[4]>8 || light[5]>8) return false;
    for (unsigned i=0;i<11;i++) if (!(light[i]>=0 && light[i]<=65504)) return false;
    memcpy(&pending.parts,src+156,4);
    if (!pending.parts || pending.parts>8 || (mode==3 && bytes!=160+48*pending.parts)) return false;
    uint32_t start=0;
    for (unsigned i=0;i<pending.parts;i++) {
      float row[12];
      memcpy(row,src+160+48*i,sizeof row);
      for (unsigned j=0;j<12;j++) if (!isfinite(row[j]) || row[j]<0 ||
          (j!=11 && row[j]>65504)) return false;
      if (row[3]>1 || row[4]>1 || row[5]>8 || !row[6] || row[6]>4096 || ((uint32_t)row[7]&128) ||
          ((uint32_t)row[7]&15)>8 || ((uint32_t)row[7]&15)==1 || row[7]!=(uint32_t)row[7] || row[11]<=start || row[11]>p->count ||
          row[11]!=(uint32_t)row[11] || (uint32_t)row[11]%3) return false;
      pending.ends[i]=start=(uint32_t)row[11];
    }
    if (start!=p->count) return false;
  } else if (p->smooth) {
    if (mode != 1 || bytes < 160) return false;
    memcpy(&strips, (const unsigned char *)constants+156, 4);
    if (strips > 64 || bytes != 160+48*strips) return false;
  } else if ((mode != (p->frames ? 2 : 0) && !(mode==-1 && !p->frames && p->skin)) || bytes != 112) return false;
  uint32_t layout[4];
  memcpy(layout, (const unsigned char *)constants+96, sizeof layout);
  uint32_t n = layout[1];
  // Mode -1 prefixes receiver rows with packed gfx.Placement values.
  if (mode==-1) {
    size_t rows=vertex_bytes/16;
    if (!n || n>p->capacity || rows<=p->receivers ||
        rows-p->receivers>(size_t)(p->capacity-n)*p->stride) return false;
    pending.placed=(uint32_t)(rows-p->receivers);
    for (uint32_t i=0;i<pending.placed;i++) {
      float xyz[3];
      uint32_t pose;
      const unsigned char *src=(const unsigned char*)vertices+i*16;
      memcpy(xyz,src,12);
      memcpy(&pose,src+12,4);
      if (pose>=n || !isfinite(xyz[0]) || !isfinite(xyz[1]) || !isfinite(xyz[2])) return false;
    }
  }
  if (layout[0] != p->stride || n > p->capacity || layout[3] != p->joints ||
      vertex_bytes != 16ull*((p->skin ? 0 : p->stride*n) + p->receivers+pending.placed) ||
      (p->skin && (!palette || palette_bytes != 48ull*n*p->joints))) return false;
  if (floats != (size_t)n*p->targets || (floats && !weights)) return false;
  for (size_t i=0;i<floats;i++) if (!isfinite(weights[i])) return false;
  size_t cost = floats*4 + bytes + vertex_bytes + (p->skin ? palette_bytes : 0);
  if (cost > p->frame_limit) return false;
  pending.instances=n;
  pending.strips=strips;
  pending.shadows=layout[2]!=0;
  p->can_redraw=false;
  *draw=pending;
  p->frame_bytes = cost;
  wgpuQueueWriteBuffer(queue,p->constants,0,constants,bytes-extra);
  if (extra) wgpuQueueWriteBuffer(queue,p->additional,0,(const unsigned char*)constants+1376,extra);
  if (vertex_bytes) wgpuQueueWriteBuffer(queue, p->vertices,
      p->skin ? 16ull*n*p->stride : 0, vertices, vertex_bytes);
  if (floats) wgpuQueueWriteBuffer(queue,p->coefficients,0,weights,floats*4);
  if (n && p->skin) wgpuQueueWriteBuffer(queue, p->palette, 0, palette, palette_bytes);
  return true;
}

static bool lit_upload(LitPass *p, WGPUQueue queue, LitDraw *draw, const void *constants, size_t bytes,
                       const void *vertices, size_t vertex_bytes,
                       const void *palette, size_t palette_bytes) {
  return lit_upload_morph(p,queue,draw,constants,bytes,vertices,vertex_bytes,palette,palette_bytes,NULL,0);
}

// Byte range of the trailing normal/tangent pairs for this dispatch.
// Borrow p->vertices only after recording deformation and before slot reuse.
static inline bool lit_frame_range(const LitPass *p, LitDraw draw, uint64_t budget,
                                   uint64_t *offset, uint64_t *bytes) {
  if (!p || !p->frames || !p->vertices || !offset || !bytes ||
      !draw.instances || draw.instances > p->capacity) return false;
  uint64_t size = wgpuBufferGetSize(p->vertices), need = 32ull*draw.instances*p->stride;
  if (need > budget || need > size) return false;
  *offset = size-need;
  *bytes = need;
  return true;
}

static bool lit_deform(LitPass *p, WGPUCommandEncoder encoder, LitDraw draw) {
  uint32_t n = draw.instances;
  if (!p->surface || n > p->capacity) return false;
  p->can_redraw=false;
  if (n && p->skin) {
    WGPUComputePassDescriptor desc = WGPU_COMPUTE_PASS_DESCRIPTOR_INIT;
    WGPUPassTimestampWrites ts = WGPU_PASS_TIMESTAMP_WRITES_INIT;
    ts.querySet = p->timestamps;
    ts.beginningOfPassWriteIndex = 0;
    ts.endOfPassWriteIndex = 1;
    if (p->timestamps) desc.timestampWrites = &ts;
    WGPUComputePassEncoder compute = wgpuCommandEncoderBeginComputePass(encoder, &desc);
    if (!compute) return false;
    wgpuComputePassEncoderSetPipeline(compute, p->skin);
    wgpuComputePassEncoderSetBindGroup(compute, 0, p->deform, 0, NULL);
    wgpuComputePassEncoderDispatchWorkgroups(compute, (n*p->stride+63)/64, 1, 1);
    wgpuComputePassEncoderEnd(compute);
    wgpuComputePassEncoderRelease(compute);
  }
  return true;
}

static bool lit_draw(LitPass *p, WGPUCommandEncoder encoder, LitDraw draw, bool shadow,
                     WGPUTextureView target) {
  uint32_t n = draw.instances;
  if (!p->surface || n > p->capacity || (!shadow && !target)) return false;
  if (draw.placed && (!n || !p->skin || p->smooth || p->frames || p->normal ||
      draw.placed>(p->capacity-n)*p->stride)) return false;
  uint32_t actors=draw.placed ? draw.placed : n;
  if (draw.fine_indices || draw.fine_instances || draw.fine_shadows) {
    if (p->normal || !draw.fine_indices || draw.fine_indices>=p->count ||
        draw.fine_indices%3 || draw.fine_instances>actors) return false;
  }
  if (shadow) p->can_redraw=false;
  if (shadow && (!n || !draw.shadows)) return true;
  if (p->normal) {
    if (!draw.parts || draw.parts>8 || draw.ends[draw.parts-1]!=p->count) return false;
    for (unsigned i=0;i<draw.parts;i++)
      if (draw.ends[i]%3 || draw.ends[i]<=(i ? draw.ends[i-1] : 0)) return false;
  }
  WGPURenderPassDepthStencilAttachment depth = WGPU_RENDER_PASS_DEPTH_STENCIL_ATTACHMENT_INIT;
  depth.view = shadow ? p->shadow : p->depth;
  depth.depthLoadOp = WGPULoadOp_Clear;
  depth.depthStoreOp = shadow ? WGPUStoreOp_Store : WGPUStoreOp_Discard;
  depth.depthClearValue = 1;
  WGPURenderPassColorAttachment color = WGPU_RENDER_PASS_COLOR_ATTACHMENT_INIT;
  color.view = target;
  color.loadOp = WGPULoadOp_Clear;
  color.storeOp = WGPUStoreOp_Store;
  color.clearValue = p->coverage ? (WGPUColor){0,0,0,0} : (WGPUColor){0.05,0.085,0.15,1};
  if (!p->coverage && draw.sky[3]==1)
    color.clearValue=(WGPUColor){draw.sky[0],draw.sky[1],draw.sky[2],1};
  WGPURenderPassDescriptor rp = WGPU_RENDER_PASS_DESCRIPTOR_INIT;
  rp.depthStencilAttachment = &depth;
  WGPUPassTimestampWrites ts = WGPU_PASS_TIMESTAMP_WRITES_INIT;
  ts.querySet = p->timestamps;
  ts.beginningOfPassWriteIndex = shadow ? 2 : 4;
  ts.endOfPassWriteIndex = ts.beginningOfPassWriteIndex + 1;
  if (p->timestamps) rp.timestampWrites = &ts;
  if (!shadow) {
    rp.colorAttachmentCount = 1;
    rp.colorAttachments = &color;
  }
  WGPURenderPassEncoder pass = wgpuCommandEncoderBeginRenderPass(encoder, &rp);
  if (!pass) return false;
  wgpuRenderPassEncoderSetPipeline(pass, shadow ? p->sun : p->color);
  wgpuRenderPassEncoderSetBindGroup(pass, 0, shadow ? p->caster : p->surface, 0, NULL);
  wgpuRenderPassEncoderSetIndexBuffer(pass, p->indices, WGPUIndexFormat_Uint32, 0, WGPU_WHOLE_SIZE);
  if (shadow && p->spot_tile) {
    uint32_t side=p->spot_tile;
    if (draw.spot) {
      wgpuRenderPassEncoderSetViewport(pass,side,0,side,side,0,1);
      wgpuRenderPassEncoderSetScissorRect(pass,side,0,side,side);
      if (p->cutouts) {
        uint32_t first=0;
        for (uint32_t i=0;i<draw.parts;i++) {
          wgpuRenderPassEncoderDrawIndexed(pass,draw.ends[i]-first,n,first,0,(8+i)*n);
          first=draw.ends[i];
        }
      } else wgpuRenderPassEncoderDrawIndexed(pass,p->count,n,0,0,n);
    }
    wgpuRenderPassEncoderSetViewport(pass,0,0,side,side,0,1);
    wgpuRenderPassEncoderSetScissorRect(pass,0,0,side,side);
  }
  if (n && draw.fine_indices) {
    uint32_t fine=shadow && draw.fine_shadows ? actors : draw.fine_instances;
    if (fine) wgpuRenderPassEncoderDrawIndexed(pass,draw.fine_indices,fine,0,0,0);
    if (fine<actors) wgpuRenderPassEncoderDrawIndexed(pass,p->count-draw.fine_indices,actors-fine,
        draw.fine_indices,0,fine);
  } else if (n && p->normal && (!shadow || p->cutouts)) {
    uint32_t first=0;
    for (uint32_t i=0;i<draw.parts;i++) {
      wgpuRenderPassEncoderDrawIndexed(pass,draw.ends[i]-first,n,first,0,i*n);
      first=draw.ends[i];
    }
  } else if (n) wgpuRenderPassEncoderDrawIndexed(pass, p->count, actors, 0, 0, 0);
  if (!shadow && !p->coverage && p->tail)
    wgpuRenderPassEncoderDrawIndexed(pass, p->tail, 1, p->count, (int32_t)p->stride*((int32_t)n-1)+(int32_t)draw.placed, 0);
  if (!shadow && !p->coverage && p->particles && draw.strips && draw.strips <= 64) {
    wgpuRenderPassEncoderSetPipeline(pass, p->translucent);
    wgpuRenderPassEncoderSetBindGroup(pass, 0, p->particles, 0, NULL);
    wgpuRenderPassEncoderDraw(pass, 6, draw.strips, 0, 0);
  }
  wgpuRenderPassEncoderEnd(pass);
  wgpuRenderPassEncoderRelease(pass);
  return true;
}

// Call after upload, then submit this encoder before any subsequent queue
// write to the slot. A discarded encoder must be followed by a full record.
static inline bool lit_record(LitPass *p,WGPUCommandEncoder enc,LitDraw draw,WGPUTextureView target) {
  if (!p || !enc || !target || !lit_deform(p,enc,draw) ||
      !lit_draw(p,enc,draw,true,NULL) || !lit_draw(p,enc,draw,false,target)) return false;
  p->retained=draw;
  p->can_redraw=true;
  return true;
}

// Replace only the joint palette. Caller preserves the entire layout,
// receiver data, camera, lights, material table and any morph weights.
// As with lit_record, submit the encoder before reusing this slot.
static inline bool lit_repose(LitPass *p,WGPUQueue queue,WGPUCommandEncoder enc,WGPUTextureView target,
                              const void *palette,size_t bytes) {
  if (!p || !p->can_redraw || !queue || queue!=p->upload_queue || !enc || !target ||
      !p->skin || !palette || !bytes || bytes>p->frame_limit ||
      bytes!=48ull*p->retained.instances*p->joints) return false;
  wgpuQueueWriteBuffer(queue,p->palette,0,palette,bytes);
  p->frame_bytes=bytes;
  return lit_record(p,enc,p->retained,target);
}

// Reuse the last recorded geometry, materials and shadow map. The application
// guarantees the camera move preserves visibility, LOD and transparency order.
static inline bool lit_redraw(LitPass *p,WGPUQueue queue,WGPUCommandEncoder enc,WGPUTextureView target,
                              const void *camera,size_t bytes) {
  if (!p || !p->can_redraw || !queue || queue!=p->upload_queue || !enc || !target ||
      !camera || bytes!=64 || bytes>p->frame_limit) return false;
  float v[16];
  memcpy(v,camera,sizeof v);
  for (unsigned i=0;i<16;i++) if (!isfinite(v[i])) return false;
  if (v[11]<=0 || v[15]<=v[11]) return false;
  if (!lit_draw(p,enc,p->retained,false,target)) return false;
  wgpuQueueWriteBuffer(queue,p->constants,0,camera,bytes);
  p->frame_bytes=bytes;
  return true;
}

static bool lit_encode(LitPass *p, WGPUQueue queue, WGPUCommandEncoder encoder,
                       WGPUTextureView target, const void *constants, size_t bytes,
                       const void *vertices, size_t vertex_bytes,
                       const void *palette, size_t palette_bytes) {
  LitDraw draw;
  return target && lit_upload(p, queue, &draw, constants, bytes, vertices, vertex_bytes, palette, palette_bytes)
      && lit_record(p,encoder,draw,target);
}

// Application-owned fixed slots. A revision identifies the mesh, material,
// shader, target configuration and budgets together. Borrow until eviction.
// Evict only after submitting any recorded commands. No global device state.
typedef struct { WGPUDevice device; uint64_t revision; LitPass pass; } LitSlot;

static inline LitPass *lit_find(LitSlot *slots, size_t count, WGPUDevice device, uint64_t revision) {
  for (size_t i=0; i<count; ++i)
    if (slots[i].device == device && slots[i].revision == revision && slots[i].pass.surface)
      return &slots[i].pass;
  return NULL;
}

static inline void lit_evict(LitSlot *slot) {
  lit_close(&slot->pass);
  *slot = (LitSlot){0};
}
