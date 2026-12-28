#pragma once
static const char prepare[]={
#embed "prepare.wgsl"
},compact[]={
#embed "compact.wgsl"
},halo[]={
#embed "halo.wgsl"
},spark[]={
#embed "spark.wgsl"
};
static const WGPUStringView dust_code[]={
  {prepare,sizeof prepare},{compact,sizeof compact},{halo,sizeof halo},{spark,sizeof spark}
};

static void dust_limits(Capture c) {
  WGPULimits l=WGPU_LIMITS_INIT;
  CHECK(wgpuDeviceGetLimits(c.device,&l)==WGPUStatus_Success);
  CHECK(l.maxTextureDimension2D>=512 && l.maxStorageBuffersPerShaderStage>=3 &&
        l.maxComputeInvocationsPerWorkgroup>=64 && l.maxComputeWorkgroupSizeX>=64 &&
        l.maxBufferSize>=40960 && l.maxStorageBufferBindingSize>=40960 && l.maxBindingsPerBindGroup>=4);
}
