#define _POSIX_C_SOURCE 200809L
#include "skin.h"
#include <assert.h>
#include <math.h>
#include <stdio.h>
#include <time.h>

enum { N = 10280, M = 61440 };
static uint8_t bytes[1 << 20];
static gfx_Vertex vertices[50*N];
static uint32_t indices[M];

static double milliseconds(void) {
    struct timespec t;
    assert(clock_gettime(CLOCK_MONOTONIC, &t) == 0);
    return t.tv_sec*1000.0 + t.tv_nsec*1e-6;
}

int main(int argc, char **argv) {
    FILE *f = fopen("web/coil.glb", "rb");
    assert(f);
    size_t n = fread(bytes, 1, sizeof bytes, f);
    assert(feof(f));
    fclose(f);
    float sum;
    static animation_BindVertex bind[N];
    animation_JointMatrix packed[34];
    uint32_t metadata[6];
    float times[] = {0, 1};
    assert(!skin_extract(bytes,n,times,2,bind,N,packed,33,metadata,6));
    assert(skin_extract(bytes,n,times,2,bind,N,packed,34,metadata,6));
    gfx_Joint compact[34];
    _Static_assert(sizeof(gfx_Joint)==48, "lit palette stride");
    assert(!skin_compact(packed,34,compact,33));
    assert(skin_compact(packed,34,compact,34));
    for (int j=0; j<34; ++j) for (int k=0; k<4; ++k) {
        assert(compact[j].x[k] == packed[j].columns[4*k]);
        assert(compact[j].y[k] == packed[j].columns[4*k+1]);
        assert(compact[j].z[k] == packed[j].columns[4*k+2]);
    }
    for (int k=0; k<16; ++k) {
        animation_JointMatrix bad = packed[0];
        bad.columns[k] = k%4==3 ? 0.5f : NAN;
        assert(!skin_compact(&bad,1,compact,1));
        bad.columns[k] = INFINITY;
        assert(!skin_compact(&bad,1,compact,1));
    }
    assert(metadata[0] == N && metadata[1] == M && metadata[2] == 17 && metadata[3] == 18);
    assert(packed[0].columns[15] == 1.0f && packed[17].columns[0] < 0.9f);
    assert(bind[0].position[3] == 1.0f && bind[0].normal[3] == 0.0f);
    assert(!skin_batch(bytes,n,0,1,1,vertices,N-1,indices,M,&sum,1));
    assert(!skin_batch(bytes,n,NAN,1,1,vertices,N,indices,M,&sum,1));
    assert(skin_batch(bytes,n,0,1,1,vertices,N,indices,M,&sum,1));
    assert(indices[M-1] == N-1 && indices[0] == 0);
    assert(fabsf(vertices[0].position[0]+2.0f) < 0.00001f);
    float rest = vertices[2560].position[1];
    assert(skin_batch(bytes,n,1,1,1,vertices,N,indices,M,&sum,1));
    assert(vertices[2560].position[1] > rest+0.3f);
    for (int i = 0; i < N; ++i) {
        float *a = vertices[i].normal;
        assert(fabsf(a[0]*a[0]+a[1]*a[1]+a[2]*a[2]-1.0f) < 0.0001f);
    }
    int counts[] = {1,10,50};
    if (argc == 2) {
        const float start[] = {0,2.75f,0.375f};
        FILE *reference = fopen(argv[1],"wb");
        assert(reference);
        for (int k=0; k<3; ++k) {
            int count = counts[k];
            assert(skin_batch(bytes,n,start[k],1,count,vertices,N*count,indices,M,&sum,1));
            assert(fwrite(vertices,sizeof *vertices,N*count,reference) == (size_t)N*count);
        }
        assert(!fclose(reference));
        return 0;
    }
    for (int k=0; k<3; ++k) {
        int count = counts[k];
        double start = milliseconds();
        assert(skin_batch(bytes,n,0,60,count,vertices,N*count,indices,M,&sum,1));
        double elapsed = milliseconds()-start;
        assert(isfinite(sum) && !blood_last_trap_code());
        if (count>1) assert(vertices[0].position[0] != vertices[N*(count-1)].position[0]);
        printf("instances=%d ms/frame=%.3f checksum=%.6f\n",count,elapsed/60,sum);
    }
}
