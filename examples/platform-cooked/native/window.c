// Application-owned SDL presentation and file scheduling. The generated Blood
// static library imports bs_local_pull synchronously on this same main thread.
#define _POSIX_C_SOURCE 200809L
#include "preview.h"
#include "capture.h"
#include "list.h"
#include "surface.h"
#include "adapter.h"
#include "files.h"
#include <stdatomic.h>

// At most one delayed observation. A callback may arrive on another thread.
// It only touches process-lifetime storage, never the released viewer.
static atomic_uint_fast64_t completed;
static void done(WGPUQueueWorkDoneStatus status,WGPUStringView message,void *a,void *b) {
    atomic_store(&completed,status==WGPUQueueWorkDoneStatus_Success ? monotonic_ns() : UINT64_MAX);
}

typedef struct {
    animation_BindVertex bind[65536];
    animation_JointMatrix poses[32768];
    float xyz[196608];
    uint32_t vertices, joints, ticks;
} Clip;

static bool sample(Clip *clip, uint32_t tick) {
    return tick<clip->ticks && bs_local_deform(clip->bind,clip->vertices,
        clip->poses+tick*clip->joints,clip->joints,clip->xyz,3*clip->vertices)==1;
}

typedef struct {
    platform_ReloadState batch;
    uint8_t accepted[4096];
    bool burst, hold, approve;
    uint64_t completion_start, completion_revision;
    unsigned budget, pulls;
    uint64_t transport, yielding, eof, first_frame;
    Clip *clip;
    const char *pin;
    bool paused, report, pause_key;
    int32_t last_tick;
    uint32_t window, root, request;
    bool quit, reload, cancel, configured;
    uint64_t elapsed, previous, frames, next;
    Capture gpu;
    WGPUSurface surface;
    WGPUSurfaceConfiguration config;
    DrawList list;
    DrawMesh mesh;
    DrawMaterial paint;
    DrawTarget depth;
} Viewer;

static void pump(Viewer *v) {
    if (v->completion_start) {
        wgpuDevicePoll(v->gpu.device,false,NULL);
        uint64_t finish=atomic_load(&completed);
        if (finish) {
            printf("Queue revision %llu %.3f ms\n",(unsigned long long)v->completion_revision,
                finish==UINT64_MAX ? -1.0 : (finish-v->completion_start)/1e6);
            v->completion_start=0;
        }
    }
    int words[5];
    while (bs_window_poll(v->window,words,5)) {
        if (words[0]==7) v->quit=true;
        if (words[0]==4 || (words[0]==2 && words[1]==SDL_SCANCODE_P)) v->pause_key=false;
        if (words[0]!=1) continue;
        switch (words[1]) {
        case SDL_SCANCODE_ESCAPE: v->quit=true; break;
        case SDL_SCANCODE_C: v->cancel=true; break;
        case SDL_SCANCODE_RETURN: v->approve=true; break;
        case SDL_SCANCODE_G: case SDL_SCANCODE_V: case SDL_SCANCODE_R:
            v->hold=words[1]==SDL_SCANCODE_G;
            v->burst=words[1]!=SDL_SCANCODE_R;
            v->reload=true;
            break;
        case SDL_SCANCODE_SPACE:
            v->elapsed=v->previous=0;
            v->paused=false;
            break;
        case SDL_SCANCODE_P:
            if (v->pause_key) break;
            v->pause_key=true;
            v->paused=!v->paused;
            v->previous=0;
            break;
        case SDL_SCANCODE_1: case SDL_SCANCODE_2: case SDL_SCANCODE_3: case SDL_SCANCODE_4:
            if (v->clip) {
                uint32_t tick=v->clip->ticks*(words[1]-SDL_SCANCODE_1)/4;
                v->elapsed=(tick*1000000000ull+59)/60;
                v->paused=v->report=true;
            }
            break;
        }
    }
    if (v->quit) return;
    SDL_Window *window=bs_window_borrow(v->window);
    int w,h;
    SDL_GetWindowSizeInPixels(window,&w,&h);
    if (!v->mesh.count || bs_window_suspended(v->window) || w<=0 || h<=0 || (SDL_GetWindowFlags(window)&SDL_WINDOW_MINIMIZED)) {
        v->previous=0;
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
        uint64_t stamp=bs_window_now_ns();
        if (!v->paused && v->previous) v->elapsed+=stamp-v->previous;
        v->previous=stamp;
        Clip *clip=v->clip;
        int tick=bs_local_frame(v->elapsed,clip->ticks,w,h,v->mesh.count,&pass,1,&draw,1,&paint,1);
        CHECK(tick>=0 && !blood_last_trap_code());
        if (tick!=v->last_tick) {
            CHECK(sample(clip,tick));
            CHECK(dl_update(&v->mesh,clip->xyz,clip->vertices*3));
            v->last_tick=tick;
        }
        if (v->report) {
            printf("Phase %d Y %.9g\n",tick,clip->vertices>2560 ? clip->xyz[2560*3+1] : 0.0f);
            fflush(stdout);
            v->report=false;
        }
        if (!v->paint.owner) CHECK(dl_material(&v->list,&v->paint,paint));
        WGPUTextureView color=wgpuTextureCreateView(texture.texture,NULL);
        WGPUCommandEncoder encoder=wgpuDeviceCreateCommandEncoder(v->gpu.device,NULL);
        CHECK(dl_encode(&v->list,encoder,&v->depth,color,&pass,&draw,1,&v->mesh,1,&v->paint,1));
        WGPUCommandBuffer cmd=wgpuCommandEncoderFinish(encoder,NULL);
        wgpuQueueSubmit(v->gpu.queue,1,&cmd);
        if (v->first_frame) {
            printf("First submit %.3f ms\n",(monotonic_ns()-v->first_frame)/1e6);
            if (!v->completion_start) {
                v->completion_start=v->first_frame;
                v->completion_revision=bs_local_revision(&v->batch,1);
                atomic_store(&completed,0);
                WGPUQueueWorkDoneCallbackInfo info=WGPU_QUEUE_WORK_DONE_CALLBACK_INFO_INIT;
                info.mode=WGPUCallbackMode_AllowSpontaneous;
                info.callback=done;
                wgpuQueueOnSubmittedWorkDone(v->gpu.queue,info);
            }
        }
        wgpuCommandBufferRelease(cmd);
        wgpuCommandEncoderRelease(encoder);
        wgpuTextureViewRelease(color);
        CHECK(wgpuSurfacePresent(v->surface)==WGPUStatus_Success);
        if (v->first_frame) {
            printf("First present %.3f ms\n",(monotonic_ns()-v->first_frame)/1e6);
            v->first_frame=0;
        }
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
static int64_t read_chunk(uint32_t slot,uint64_t limit,uint8_t *dst,size_t capacity) {
    Viewer *v=loading;
    if (!v || slot>1) return -1;
    if (!v->request) {
        const char *name=slot ? "clip.bmas":"mesh.bmas";
        int64_t id=bs_files_begin(v->root,(const uint8_t *)name,strlen(name),limit);
        if (id<=0) return id;
        v->request=(uint32_t)id;
    }
    bool yield = v->pulls++ % v->budget == 0;
    for (;;) {
        if (yield) {
            uint64_t start=monotonic_ns();
            pump(v);
            v->yielding+=monotonic_ns()-start;
        }
        if (v->quit || v->cancel || v->reload) {
            CHECK(bs_files_cancel(v->request)==1);
            return -8;
        }
        int64_t n=bs_files_poll(v->request,dst,capacity);
        if (n==-7 && !yield) {
            // Retry once inside this budget. Yield if the worker is still busy.
            SDL_Delay(1);
            n=bs_files_poll(v->request,dst,capacity);
        }
        if (n==-7) { yield=true; continue; }
        if (n<=0) {
            CHECK(bs_files_release(v->request)==1);
            v->request=0;
        }
        return n;
    }
}

int64_t bs_local_pull(uint32_t slot,uint64_t limit,uint8_t *dst,size_t capacity) {
    uint64_t start=monotonic_ns();
    int64_t n=read_chunk(slot,limit,dst,capacity);
    uint64_t end=monotonic_ns();
    if (loading) {
        loading->transport+=end-start;
        if (slot==1 && n==0) loading->eof=end;
    }
    return n;
}

static int await_frame(Viewer *v,SDL_Window *window) {
    v->approve=false;
    SDL_SetWindowTitle(window,"Staged | Enter apply | C cancel");
    uint64_t start=monotonic_ns(), before=v->frames;
    int result=0;
    while (!result) {
        uint64_t prior=v->frames;
        pump(v);
        if (v->quit || v->cancel || v->reload) { result=-8; break; }
        result=bs_local_gate(v->frames-before,monotonic_ns()-start,v->approve && v->frames>prior);
    }
    printf("Hold frames=%llu ms=%.3f result=%d\n",(unsigned long long)(v->frames-before),
        (monotonic_ns()-start)/1e6,result);
    return result;
}

static void load(Viewer *v) {
    uint64_t start=monotonic_ns();
    v->budget=v->burst ? 4 : 1;
    v->pulls=0;
    v->transport=v->yielding=v->eof=0;
    uint64_t ticket=bs_local_begin(&v->batch,1);
    CHECK(ticket);
    Clip *pending=NULL;
    static uint32_t indices[196608];
    uint32_t out[5]={0};
    uint8_t manifest[4096];
    SDL_Window *window=bs_window_borrow(v->window);
    uint64_t before=v->frames;
    int64_t size=bs_files_read(v->root,(const uint8_t *)"manifest.json",13,manifest,sizeof manifest);
    SDL_SetWindowTitle(window,"Loading | C cancel");
    v->cancel=v->reload=false;
    loading=v;
    int result = -2;
    bool reuse=false;
    uint64_t begin=monotonic_ns();
    if (size>0) {
        if (v->pin && !bs_local_pin(manifest,size,(const uint8_t *)v->pin,strlen(v->pin)))
            result = -14;
        else if (v->budget>1 && v->clip && bs_local_same(&v->batch,1,v->accepted,sizeof v->accepted,manifest,size)) {
            reuse=true;
            result=bs_local_recheck(manifest,size);
        } else {
            pending=malloc(sizeof *pending);
            CHECK(pending);
            result=bs_local_preview(manifest,size,out,5,
                pending->bind,65536,pending->poses,32768,indices,196608);
        }
    }
    uint64_t end=monotonic_ns();
    loading=NULL;
    if (v->request) {
        CHECK(bs_files_release(v->request)==1);
        v->request=0;
    }
    bool held=result==1 && v->hold && v->clip;
    if (held) {
        result=await_frame(v,window);
        if (result==1) {
            // Discard a stale candidate before allocating a GPU mesh. Check
            // again at commit, since allocation can take time.
            uint8_t check[4096];
            int64_t n=bs_files_read(v->root,(const uint8_t *)"manifest.json",13,check,sizeof check);
            if (n!=size || memcmp(manifest,check,(size_t)size)) result=-13;
        }
    }
    DrawMesh next={0};
    uint64_t upload=0;
    if (result==1 && !reuse) {
        uint64_t stamp=monotonic_ns();
        pending->vertices=out[0];
        pending->joints=out[1];
        pending->ticks=out[4];
        if (!sample(pending,0) || !dl_mesh(&v->list,&next,pending->xyz,out[0]*3,indices,out[3])) result=-11;
        upload=monotonic_ns()-stamp;
    }
    if (result==1) {
        // A held candidate already pumped through the release frame.
        if (!held) pump(v);
        uint8_t latest[4096];
        int64_t n=bs_files_read(v->root,(const uint8_t *)"manifest.json",13,latest,sizeof latest);
        if (v->quit || v->cancel || v->reload) result=-8;
        else if (n<=0) result=-13;
        else if (reuse) result=bs_local_retain(&v->batch,1,ticket,manifest,size,latest,n,v->accepted,sizeof v->accepted);
        else result=bs_local_commit(&v->batch,1,ticket,manifest,size,latest,n,v->accepted,sizeof v->accepted);
    }
    if (result==1) {
        dl_mesh_close(&v->mesh);
        v->first_frame=start;
        v->mesh=next;
        free(v->clip);
        v->clip=pending;
        v->last_tick=0;
        v->elapsed=v->previous=0;
        v->paused=v->report=false;
    } else {
        bs_local_cancel(&v->batch,1,ticket);
        dl_mesh_close(&next);
        free(pending);
    }
    uint64_t split=v->eof ? v->eof : end;
    printf("Timing start=%llu budget=%u pulls=%u reuse=%d yield=%.3f read=%.3f verify=%.3f finish=%.3f upload=%.3f total=%.3f\n",
        (unsigned long long)start,v->budget,v->pulls,reuse,v->yielding/1e6,(v->transport-v->yielding)/1e6,
        (split-begin-v->transport)/1e6,(end-split)/1e6,upload/1e6,(monotonic_ns()-start)/1e6);
    printf("Revision %llu\n",(unsigned long long)bs_local_revision(&v->batch,1));
    const char *state=result==0 ? "Unchanged" : result==1 ? "Ready" : result==-8 ? "Cancelled" : result==-16 ? "Expired" : "Rejected";
    char title[96];
    snprintf(title,sizeof title,"%s | R reload | P pause | 1-4 seek | Space replay | Esc close",state);
    SDL_SetWindowTitle(window,title);
    printf("%s (%d) %u indices, %llu frames during load\n",state,result,v->mesh.count,
           (unsigned long long)(v->frames-before));
    fflush(stdout);
}

int main(int argc, char **argv) {
    if (argc>2) return 2;
    Viewer v={0};
    if (argc==2) v.pin=argv[1];
    int64_t root=bs_files_root((const uint8_t *)".",1);
    CHECK(root>0);
    v.root=(uint32_t)root;
    v.window=bs_window_open(640,300);
    CHECK(v.window);
    WGPUInstance instance=example_instance();
    v.surface=bs_window_surface(instance,v.window);
    CHECK(v.surface);
    v.gpu=example_device(instance,v.surface);
    size_t total, vulkan;
    BsAdapter selected;
    CHECK(bs_adapter_count(instance,WGPUInstanceBackend_All,&total));
    CHECK(bs_adapter_count(instance,WGPUInstanceBackend_Vulkan,&vulkan));
    CHECK(bs_adapter_info(v.gpu.adapter,&selected));
    printf("Adapters %zu, Vulkan %zu, selected backend %d, timestamp support %d\n",
           total,vulkan,selected.backend,selected.timestamps);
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
    free(v.clip);
    dl_mesh_close(&v.mesh);
    dl_material_close(&v.paint);
    dl_target_close(&v.depth);
    dl_close(&v.list);
    wgpuSurfaceRelease(v.surface);
    capture_close(v.gpu);
    bs_window_close(v.window);
    CHECK(bs_files_close(v.root)==1);
}
