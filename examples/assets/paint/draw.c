#define _POSIX_C_SOURCE 200809L
#include "capture.h"
#include "lit.h"

enum { W=384, T=2048, Bytes=T*T*4 };
void draw_paint(const void *bind,const float *frames,const void *packet,uint32_t length,
                const void *color,const void *normal,const void *orm,void *out) {
    uint32_t N;
    memcpy(&N,(const uint8_t *)packet+96,sizeof N);
    CHECK(N>=23322 && N<=46644);
    Capture c=capture_open(W,W);
    uint32_t *indices=malloc(N*sizeof(uint32_t));
    CHECK(indices);
    for (uint32_t i=0;i<N;i++) indices[i]=i;
    LitAtlas atlas={.rgba=color,.width=T,.height=T,.bytes=Bytes,.format=LitSRGB8,
        .filter=LitLinear,.address=LitRepeat,.cull=LitBack,.frames=true,
        .normal=normal,.normal_width=T,.normal_height=T,.normal_bytes=Bytes,
        .metallic_roughness={orm,T,T,Bytes},.emissive={color,T,T,Bytes}};
    LitBudget budget={96<<20,2048,W*W*4};
    LitPass p=lit_morph_open(c.device,c.queue,WGPUTextureFormat_RGBA8Unorm,W,W,
        indices,N,0,N,1,0,256,bind,48*N,1,atlas,budget,frames,16*N);
    free(indices);
    CHECK(p.surface);
    // The public native material path takes a palette and one or more targets.
    const float identity[]={1,0,0,0,0,1,0,0,0,0,1,0},zero=0;
    LitDraw draw={0};
    CHECK(lit_upload_morph(&p,c.queue,&draw,packet,length,&zero,0,identity,sizeof identity,&zero,1));
    WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
    CHECK(lit_record(&p,enc,draw,c.view));
    memcpy(out,capture_read(c,enc),W*W*4);
    wgpuBufferUnmap(c.readback);
    lit_close(&p);
    capture_close(c);
}
