#define _POSIX_C_SOURCE 200809L
#include "capture.h"
#include "lit.h"

enum { W=512,H=256 };
void draw_mask(const void *bind,const float *frames,const void *packet,
               const void *color,uint32_t side,void *out,const uint8_t *spots,uint8_t *sequence) {
    Capture c=capture_open(W,H);
    const uint32_t indices[]={0,1,2,2,3,0,4,5,6,6,7,4},white=0xffffffff;
    LitAtlas atlas={.rgba=color,.width=side,.height=side,.bytes=4*side*side,.format=LitSRGB8,
        .frames=true,.cutouts=true,.normal=&white,.normal_width=1,.normal_height=1,.normal_bytes=4};
    LitBudget budget={16<<20,2048,W*H*4};
    LitPass p=lit_morph_open(c.device,c.queue,WGPUTextureFormat_RGBA8Unorm,W,H,
        indices,12,0,8,1,0,1024,bind,48*8,1,atlas,budget,frames,16*8);
    CHECK(p.surface);
    const float identity[]={1,0,0,0,0,1,0,0,0,0,1,0},zero=0;
    LitDraw draw={0};
    CHECK(lit_upload_morph(&p,c.queue,&draw,packet,608,&zero,0,identity,sizeof identity,&zero,1));
    float bad[152];
    memcpy(bad,packet,sizeof bad);
    bad[144]=-1;
    CHECK(!lit_upload_morph(&p,c.queue,&draw,bad,608,&zero,0,identity,sizeof identity,&zero,1));
    CHECK(!lit_upload_morph(&p,c.queue,&draw,packet,604,&zero,0,identity,sizeof identity,&zero,1));
    WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
    CHECK(lit_record(&p,enc,draw,c.view));
    memcpy(out,capture_read(c,enc),W*H*4);
    wgpuBufferUnmap(c.readback);
    if (spots) {
        // A directional-only target must reject the new packet before migration.
        CHECK(!lit_upload_morph(&p,c.queue,&draw,spots,1440,&zero,0,identity,sizeof identity,&zero,1));
        lit_close(&p);
        atlas.spot_shadow=true;
        p=lit_morph_open(c.device,c.queue,WGPUTextureFormat_RGBA8Unorm,W,H,
            indices,12,0,8,1,0,1024,bind,48*8,1,atlas,budget,frames,16*8);
        CHECK(p.surface);
        const size_t pixels=W*H*4;
        for (unsigned k=0;k<5;k++) {
            const void *src=k==4 ? packet : spots+(k%3)*1440;
            unsigned size=k==4 ? 608 : 1440;
            CHECK(lit_upload_morph(&p,c.queue,&draw,src,size,&zero,0,identity,sizeof identity,&zero,1));
            if (k==0) {
                float invalid[360];
                memcpy(invalid,src,1440);
                invalid[352]=-1;
                CHECK(!lit_upload_morph(&p,c.queue,&draw,invalid,1440,&zero,0,identity,sizeof identity,&zero,1));
                CHECK(!lit_upload_morph(&p,c.queue,&draw,src,1376,&zero,0,identity,sizeof identity,&zero,1));
            }
            enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
            CHECK(lit_record(&p,enc,draw,c.view));
            const void *data=capture_read(c,enc);
            if (k<3) memcpy(sequence+k*pixels,data,pixels);
            else CHECK(!memcmp(data,k==3 ? sequence : out,pixels));
            wgpuBufferUnmap(c.readback);
        }
    }
    lit_close(&p);
    capture_close(c);
}
