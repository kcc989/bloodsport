#define _POSIX_C_SOURCE 200809L
#include "capture.h"
#include "lit.h"

enum { W=384, T=2048, Bytes=T*T*4 };
static void draw_surface(const void *bind,const float *frames,const void *packet,uint32_t length,
                LitAtlas atlas,uint32_t shadow_size,void *out) {
    uint32_t N;
    memcpy(&N,(const uint8_t *)packet+96,sizeof N);
    CHECK(N>0 && N<=1048576);
    Capture c=capture_open(W,W);
    uint32_t *indices=malloc(N*sizeof(uint32_t));
    CHECK(indices);
    for (uint32_t i=0;i<N;i++) indices[i]=i;
    LitBudget budget={96<<20,2048,W*W*4};
    LitPass p=lit_morph_open(c.device,c.queue,WGPUTextureFormat_RGBA8Unorm,W,W,
        indices,N,0,N,1,0,shadow_size,bind,48*N,1,atlas,budget,frames,16*N);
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

void draw_paint(const void *bind,const float *frames,const void *packet,uint32_t length,
                const void *color,const void *normal,const void *orm,void *out) {
    uint32_t n;
    memcpy(&n,(const uint8_t *)packet+96,sizeof n);
    CHECK(n>=23322 && n<=46644);
    LitAtlas atlas={.rgba=color,.width=T,.height=T,.bytes=Bytes,.format=LitSRGB8,
        .filter=LitLinear,.address=LitRepeat,.cull=LitBack,.frames=true,
        .normal=normal,.normal_width=T,.normal_height=T,.normal_bytes=Bytes,
        .metallic_roughness={orm,T,T,Bytes},.emissive={color,T,T,Bytes}};
    draw_surface(bind,frames,packet,length,atlas,256,out);
}

void draw_base(const void *bind,const float *frames,const void *packet,
               const void *color,uint32_t w,uint32_t h,const LitMap *maps,void *out) {
    const uint32_t white=0xffffffff;
    LitAtlas atlas={.rgba=color,.width=w,.height=h,.bytes=4ull*w*h,.format=LitSRGB8,
        .filter=LitLinear,.address=LitRepeat,.cull=LitBack,.frames=true,
        .normal=&white,.normal_width=1,.normal_height=1,.normal_bytes=4};
    if (maps) {
        if (maps[0].rgba) {
            atlas.normal=maps[0].rgba;
            atlas.normal_width=maps[0].width;
            atlas.normal_height=maps[0].height;
            atlas.normal_bytes=maps[0].bytes;
        }
        atlas.metallic_roughness=maps[1];
        atlas.emissive=maps[2];
    }
    uint32_t groups;
    memcpy(&groups,(const uint8_t *)packet+156,sizeof groups);
    CHECK(groups>=1 && groups<=8);
    draw_surface(bind,frames,packet,160+48*groups,atlas,1024,out);
}
