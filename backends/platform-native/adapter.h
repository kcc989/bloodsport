#pragma once
// Optional wgpu-native 29 queries. Borrow the caller's live instance/adapter.
// The native enumeration ABI has no output capacity, so only request counts.
// The caller picks its adapter using its surface and device requirements.
#include <webgpu/wgpu.h>
#include <stdbool.h>

typedef struct {
    WGPUBackendType backend;
    WGPUAdapterType type;
    bool timestamps;
} BsAdapter;

static inline bool bs_adapter_count(WGPUInstance instance,WGPUInstanceBackend backends,size_t *count) {
    if (!instance || !count) return false;
    WGPUInstanceEnumerateAdapterOptions options = {.backends=backends};
    *count=wgpuInstanceEnumerateAdapters(instance,&options,NULL);
    return true;
}

static inline bool bs_adapter_info(WGPUAdapter adapter,BsAdapter *out) {
    if (!adapter || !out) return false;
    WGPUAdapterInfo info=WGPU_ADAPTER_INFO_INIT;
    if (wgpuAdapterGetInfo(adapter,&info)!=WGPUStatus_Success) return false;
    *out=(BsAdapter){info.backendType,info.adapterType,
                     wgpuAdapterHasFeature(adapter,WGPUFeatureName_TimestampQuery)};
    wgpuAdapterInfoFreeMembers(info);
    return true;
}
