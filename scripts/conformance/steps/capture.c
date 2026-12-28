// The same caller-owned replay and rig viewer packets as steps.js.
#define _POSIX_C_SOURCE 200809L
#include <math.h>
#include "trace.h"
#include "capture.h"
#include "lit.h"

enum { W=512, H=512, N=3716, I=12444, J=41, Frames=120 };
static rig_view_Bind mesh[N];
static rig_view_Pose poses[Frames*J];
static unsigned char glb[2<<20], atlas[4194304], keys[Frames];
static uint32_t indices[I+6], counts[4];
static float trace[Frames*40];

static size_t read_file(const char *path, void *dst, size_t max) {
    FILE *f = fopen(path, "rb");
    CHECK(f);
    size_t n = fread(dst,1,max,f);
    CHECK(n && fgetc(f)==EOF && !ferror(f) && !fclose(f));
    return n;
}

static void save(const char *path, const void *data, size_t n) {
    FILE *f = fopen(path, "wb");
    CHECK(f && fwrite(data,1,n,f)==n && !fclose(f));
}

int main(int argc, char **argv) {
    const size_t len=read_file("web/steps.glb",glb,sizeof glb);
    CHECK(read_file("web/keys.bin",keys,sizeof keys)==Frames);
    CHECK(read_file("web/knight.rgba",atlas,sizeof atlas)==sizeof atlas);
    CHECK(rig_textured(glb,len,50,mesh,N,poses,Frames*J,indices,I+6,counts,4,0.8f));
    CHECK(counts[0]==N && counts[1]==I && counts[2]==J);
    CHECK(!steps(glb,len,keys,Frames-1,0,trace,Frames*40,poses,Frames*J));
    CHECK(!steps(glb,len,keys,Frames,1,trace,Frames*40-1,poses,Frames*J));
    // Stress each editable jump before allocating GPU resources. A marker
    // may change only when the previous anchor has fully released.
    for (unsigned edit=0; edit<Frames; edit++) {
        const unsigned char original=keys[edit];
        keys[edit]=3;
        CHECK(steps(glb,len,keys,Frames,5,trace,Frames*40,poses,Frames*J)==Frames);
        for (unsigned t=0; t<Frames; t++) {
            const float *row=trace+t*40;
            for (unsigned i=0; i<40; i++) CHECK(isfinite(row[i]));
            CHECK(row[23]==keys[t]);
            if (t) {
                for (unsigned j=8; j<40; j+=16) {
                    const float *prior=row-40+j;
                    CHECK(prior[0]==0 || prior[2]==row[j+2]);
                }
            }
        }
        keys[edit]=original;
    }
    puts("All 120 native jump edits passed");
    Capture c=capture_open(W,H);
    LitPass pass=lit_material_open(c.device,c.queue,WGPUTextureFormat_RGBA8Unorm,W,H,
        indices,I,6,N,1,4,512,mesh,sizeof mesh,J,(LitAtlas){atlas,1024,1024,sizeof atlas},
        (LitBudget){SIZE_MAX,SIZE_MAX,0});
    for (unsigned mode=0; mode<6; mode++) {
        char path[64];
        struct timespec a,b;
        clock_gettime(CLOCK_MONOTONIC,&a);
        CHECK(steps(glb,len,keys,Frames,mode,trace,Frames*40,poses,Frames*J)==Frames);
        clock_gettime(CLOCK_MONOTONIC,&b);
        printf("replay %u %.3f\n",mode,(b.tv_sec-a.tv_sec)*1000.0+(b.tv_nsec-a.tv_nsec)*1e-6);
        snprintf(path,sizeof path,"trace-%u.bin",mode);
        save(path,trace,sizeof trace);
        snprintf(path,sizeof path,"palette-%u.bin",mode);
        save(path,poses,sizeof poses);
        for (int i=1;i<argc;i++) {
            unsigned t=atoi(argv[i]);
            gfx_LitView view;
            gfx_LitVertex ground[4];
            gfx_Joint joints[J];
            CHECK(t<Frames && rig_batch(mesh,N,poses,Frames*J,ground,4,&view,1,joints,J,t,1,W,H,.86f,1,1,0));
            WGPUCommandEncoder enc=wgpuDeviceCreateCommandEncoder(c.device,NULL);
            CHECK(lit_encode(&pass,c.queue,enc,c.view,&view,sizeof view,ground,sizeof ground,joints,sizeof joints));
            const unsigned char *pixels=capture_read(c,enc);
            snprintf(path,sizeof path,"frame-%u-%u.rgba",mode,t);
            save(path,pixels,4*W*H);
            wgpuBufferUnmap(c.readback);
            static gfx_LitVertex gpu[N], cpu[N+4];
            CHECK(capture_buffer(c,pass.vertices,0,gpu,sizeof gpu,sizeof gpu));
            CHECK(rig_batch(mesh,N,poses,Frames*J,cpu,N+4,&view,1,joints,J,t,1,W,H,.86f,1,0,0));
            snprintf(path,sizeof path,"gpu-%u-%u.bin",mode,t);
            save(path,gpu,sizeof gpu);
            snprintf(path,sizeof path,"cpu-%u-%u.bin",mode,t);
            save(path,cpu,sizeof gpu);
        }
    }
    lit_close(&pass);
    capture_close(c);
}
