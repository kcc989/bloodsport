// Test-only adapter for the unmodified, hash-checked MikkTSpace reference.
#include "mikktspace.h"
#include <string.h>
typedef struct { int count; const float *input; float *out; } Sample;
static int faces(const SMikkTSpaceContext *ctx) { return ((Sample *)ctx->m_pUserData)->count/3; }
static int size(const SMikkTSpaceContext *ctx,int face) { return 3; }
static const float *corner(const SMikkTSpaceContext *ctx,int f,int j) {
    return ((Sample *)ctx->m_pUserData)->input+12*(3*f+j);
}
static void pos(const SMikkTSpaceContext *ctx,float *p,int f,int j) {
    memcpy(p,corner(ctx,f,j),3*sizeof(float));
}
static void normal(const SMikkTSpaceContext *ctx,float *n,int f,int j) {
    memcpy(n,corner(ctx,f,j)+4,3*sizeof(float));
}
static void uv(const SMikkTSpaceContext *ctx,float *t,int f,int j) {
    const float *c=corner(ctx,f,j);
    t[0]=c[3]; t[1]=c[7];
}
static void save(const SMikkTSpaceContext *ctx,const float *t,float sign,int f,int j) {
    float *dst=((Sample *)ctx->m_pUserData)->out+4*(3*f+j);
    memcpy(dst,t,3*sizeof(float));
    dst[3]=sign;
}
int reference(int count,const float *input,float *out) {
    Sample sample={count,input,out};
    SMikkTSpaceInterface api={faces,size,pos,normal,uv,save,NULL};
    SMikkTSpaceContext ctx={&api,&sample};
    return genTangSpaceDefault(&ctx);
}
