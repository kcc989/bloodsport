#pragma once
static const char caster[]={
#embed "caster.wgsl"
},terrace[]={
#embed "shadow.wgsl" suffix(,)
#embed "terrace.wgsl"
},present_canopy[]={
#embed "copy.wgsl"
};
static const WGPUStringView canopy_code[]={
  {caster,sizeof caster},{terrace,sizeof terrace},{present_canopy,sizeof present_canopy}
};

static void canopy_limits(Capture c) {
  WGPULimits l=WGPU_LIMITS_INIT;
  CHECK(wgpuDeviceGetLimits(c.device,&l)==WGPUStatus_Success);
  CHECK(l.maxTextureDimension2D>=512 && l.maxSampledTexturesPerShaderStage>=2 &&
        l.maxSamplersPerShaderStage && l.maxUniformBuffersPerShaderStage &&
        l.maxDynamicUniformBuffersPerPipelineLayout && l.minUniformBufferOffsetAlignment<=256 &&
        l.maxBufferSize>=3840 && l.maxBindingsPerBindGroup>=4);
}
