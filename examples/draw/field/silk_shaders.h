#pragma once
static const char pattern[]={
#embed "caster.wgsl"
},cloth[]={
#embed "shadow.wgsl" suffix(,)
#embed "decal.wgsl" suffix(,)
#embed "silk.wgsl"
},streaks[]={
#embed "particles.wgsl"
},encode[]={
#embed "shadow.wgsl" suffix(,)
#embed "encode.wgsl"
};
static const WGPUStringView silk_code[]={
  {pattern,sizeof pattern},{cloth,sizeof cloth},{streaks,sizeof streaks},{encode,sizeof encode}
};

static void silk_limits(Capture c) {
  WGPULimits l=WGPU_LIMITS_INIT;
  CHECK(wgpuDeviceGetLimits(c.device,&l)==WGPUStatus_Success);
  CHECK(l.maxTextureDimension2D>=512 && l.maxSampledTexturesPerShaderStage>=2 &&
        l.maxSamplersPerShaderStage && l.maxUniformBuffersPerShaderStage &&
        l.maxComputeInvocationsPerWorkgroup>=128 && l.maxComputeWorkgroupSizeX>=128 &&
        l.maxComputeWorkgroupStorageSize>=512 && l.maxStorageBuffersPerShaderStage>=3 &&
        l.maxStorageBufferBindingSize>=8192 && l.maxBindingsPerBindGroup>=4);
}
