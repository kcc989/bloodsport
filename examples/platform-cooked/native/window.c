// Application-owned SDL presentation and file scheduling. The generated Blood
// static library imports bs_local_pull synchronously on this same main thread.
#define _POSIX_C_SOURCE 200809L
#include "preview.h"
#include "capture.h"
#include "list.h"
#include "surface.h"
#include "files.h"

typedef struct {
    uint32_t window, root, request;
    bool quit, reload, cancel, configured;
    uint64_t epoch, frames, next;
    Capture gpu;
    WGPUSurface surface;
    WGPUSurfaceConfiguration config;
    DrawList list;
    DrawMesh mesh;
    DrawMaterial paint;
    DrawTarget depth;
} Viewer;

static void pump(Viewer *v) {
    int words[5];
    while (bs_window_poll(v->window,words,5)) {
        if (words[0]==7) v->quit=true;
        if (words[0]!=1) continue;
        switch (words[1]) {
        case SDL_SCANCODE_ESCAPE: v->quit=true; break;
        case SDL_SCANCODE_C: v->cancel=true; break;
        case SDL_SCANCODE_R: v->reload=true; break;
        case SDL_SCANCODE_SPACE: v->epoch=bs_window_now_ns(); break;
        }
    }
    if (v->quit) return;
    SDL_Window *window=bs_window_borrow(v->window);
    int w,h;
    SDL_GetWindowSizeInPixels(window,&w,&h);
    if (!v->mesh.count || w<=0 || h<=0 || (SDL_GetWindowFlags(window)&SDL_WINDOW_MINIMIZED)) {
        SDL_Delay(5);
        return;
    }
    // Limit redraws even when presentation is uncapped. Never catch up by
    // rendering a backlog. The shared Blood clock computes the current tick.
    uint64_t now=bs_window_now_ns();
    if (now<v->next) SDL_Delay((uint32_t)((v->next-now)/1000000));
    v->next=bs_window_now_ns()+16666667;
    if (!v->configured || v->config.width!=(unsigned)w || v->config.height!=(unsigned)h) {
        v->config.width=w;
        v->config.height=h;
        wgpuSurfaceConfigure(v->surface,&v->config);
        CHECK(dl_resize(&v->list,&v->depth,w,h));
        v->configured=true;
    }
    WGPUSurfaceTexture texture=WGPU_SURFACE_TEXTURE_INIT;
    wgpuSurfaceGetCurrentTexture(v->surface,&texture);
    if (texture.status==WGPUSurfaceGetCurrentTextureStatus_SuccessOptimal ||
        texture.status==WGPUSurfaceGetCurrentTextureStatus_SuccessSuboptimal) {
        gfx_DrawPass pass;
        gfx_Draw draw;
        gfx_Solid paint;
        CHECK(bs_local_frame(bs_window_now_ns()-v->epoch,w,h,v->mesh.count,
                             &pass,1,&draw,1,&paint,1)>=0 && !blood_last_trap_code());
        if (!v->paint.owner) CHECK(dl_material(&v->list,&v->paint,paint));
        WGPUTextureView color=wgpuTextureCreateView(texture.texture,NULL);
        WGPUCommandEncoder encoder=wgpuDeviceCreateCommandEncoder(v->gpu.device,NULL);
        CHECK(dl_encode(&v->list,encoder,&v->depth,color,&pass,&draw,1,&v->mesh,1,&v->paint,1));
        WGPUCommandBuffer cmd=wgpuCommandEncoderFinish(encoder,NULL);
        wgpuQueueSubmit(v->gpu.queue,1,&cmd);
        wgpuCommandBufferRelease(cmd);
        wgpuCommandEncoderRelease(encoder);
        wgpuTextureViewRelease(color);
        CHECK(wgpuSurfacePresent(v->surface)==WGPUStatus_Success);
        v->frames++;
    } else if (texture.status!=WGPUSurfaceGetCurrentTextureStatus_Timeout &&
               texture.status!=WGPUSurfaceGetCurrentTextureStatus_Outdated) {
        fprintf(stderr,"Surface unavailable (%d)\n",texture.status);
        v->quit=true;
    }
    if (texture.status!=WGPUSurfaceGetCurrentTextureStatus_SuccessOptimal) v->config.width=0;
    if (texture.texture) wgpuTextureRelease(texture.texture);
}

static Viewer *loading;
int64_t bs_local_pull(uint32_t slot,uint64_t limit,uint8_t *dst,size_t capacity) {
    Viewer *v=loading;
    if (!v || slot>1) return -1;
    if (!v->request) {
        const char *name=slot ? "clip.bmas":"mesh.bmas";
        int64_t id=bs_files_begin(v->root,(const uint8_t *)name,strlen(name),limit);
        if (id<=0) return id;
        v->request=(uint32_t)id;
    }
    for (;;) {
        pump(v);
        if (v->quit || v->cancel || v->reload) {
            CHECK(bs_files_cancel(v->request)==1);
            return -8;
        }
        int64_t n=bs_files_poll(v->request,dst,capacity);
        if (n==-7) continue;
        if (n<=0) {
            CHECK(bs_files_release(v->request)==1);
            v->request=0;
        }
        return n;
    }
}

static void load(Viewer *v) {
    static float xyz[196608];
    static uint32_t indices[196608];
    uint32_t out[4]={0};
    uint8_t manifest[4096];
    SDL_Window *window=bs_window_borrow(v->window);
    SDL_SetWindowTitle(window,"Loading | C cancel");
    uint64_t before=v->frames;
    int64_t size=bs_files_read(v->root,(const uint8_t *)"manifest.json",13,manifest,sizeof manifest);
    v->cancel=v->reload=false;
    loading=v;
    int result=size>0 ? bs_local_preview(manifest,size,out,4,xyz,196608,indices,196608) : -2;
    loading=NULL;
    if (v->request) {
        CHECK(bs_files_release(v->request)==1);
        v->request=0;
    }
    if (result==1) {
        DrawMesh next={0};
        CHECK(dl_mesh(&v->list,&next,xyz,out[0]*3,indices,out[3]));
        dl_mesh_close(&v->mesh);
        v->mesh=next;
        v->epoch=bs_window_now_ns();
    }
    const char *state=result==1 ? "Ready" : result==-8 ? "Cancelled" : "Rejected";
    char title[96];
    snprintf(title,sizeof title,"%s | R reload | Space replay | Esc close",state);
    SDL_SetWindowTitle(window,title);
    printf("%s (%d) %u indices, %llu frames during load\n",state,result,v->mesh.count,
           (unsigned long long)(v->frames-before));
    fflush(stdout);
}

int main(void) {
    Viewer v={0};
    int64_t root=bs_files_root((const uint8_t *)".",1);
    CHECK(root>0);
    v.root=(uint32_t)root;
    v.window=bs_window_open(640,300);
    CHECK(v.window);
    WGPUInstance instance=example_instance();
    v.surface=bs_window_surface(instance,v.window);
    CHECK(v.surface);
    v.gpu=example_device(instance,v.surface);
    WGPUSurfaceCapabilities caps=WGPU_SURFACE_CAPABILITIES_INIT;
    CHECK(wgpuSurfaceGetCapabilities(v.surface,v.gpu.adapter,&caps)==WGPUStatus_Success);
    CHECK(caps.formatCount && caps.alphaModeCount);
    WGPUSurfaceConfiguration config=WGPU_SURFACE_CONFIGURATION_INIT;
    config.device=v.gpu.device;
    config.format=caps.formats[0];
    for (size_t i=0;i<caps.formatCount;i++)
        if (caps.formats[i]==WGPUTextureFormat_BGRA8Unorm || caps.formats[i]==WGPUTextureFormat_RGBA8Unorm)
            config.format=caps.formats[i];
    config.alphaMode=caps.alphaModes[0];
    wgpuSurfaceCapabilitiesFreeMembers(caps);
    v.config=config;
    CHECK(dl_open(&v.list,v.gpu.device,v.gpu.queue,config.format,1));
    v.reload=true;
    while (!v.quit) {
        if (v.reload) load(&v);
        else pump(&v);
    }
    if (v.configured) wgpuSurfaceUnconfigure(v.surface);
    dl_mesh_close(&v.mesh);
    dl_material_close(&v.paint);
    dl_target_close(&v.depth);
    dl_close(&v.list);
    wgpuSurfaceRelease(v.surface);
    capture_close(v.gpu);
    bs_window_close(v.window);
    CHECK(bs_files_close(v.root)==1);
}
