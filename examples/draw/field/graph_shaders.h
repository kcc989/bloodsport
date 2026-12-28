#pragma once
static const char quad[]={
#embed "quad.wgsl"
  },wash[]={
#embed "wash.wgsl"
  },weave[]={
#embed "weave.wgsl"
  },present[]={
#embed "present.wgsl"
  };
static const WGPUStringView code[]={{quad,sizeof quad},{wash,sizeof wash},{weave,sizeof weave},{present,sizeof present}};

static void graph_limits(Capture c) {
  WGPULimits limits=WGPU_LIMITS_INIT;
  CHECK(wgpuDeviceGetLimits(c.device,&limits)==WGPUStatus_Success);
  CHECK(limits.maxTextureArrayLayers>=6 && limits.maxSampledTexturesPerShaderStage>=3 &&
        limits.maxColorAttachments>=2 && limits.maxDynamicUniformBuffersPerPipelineLayout &&
        limits.minUniformBufferOffsetAlignment<=256 && limits.maxStorageTexturesPerShaderStage);
}
