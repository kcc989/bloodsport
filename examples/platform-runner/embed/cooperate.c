// Two paced views. One app-owned SDL queue runs while either view is active.
#include <assert.h>
#include <stdio.h>
#include <SDL2/SDL.h>
#include "pulse.h"
#include "window.h"

uint64_t bs_pcm_open(void);
int32_t bs_pcm_pause(uint64_t,int32_t);
int32_t bs_pcm_reset(uint64_t);
int32_t bs_pcm_state(uint64_t);
int32_t bs_pcm_submit(uint64_t,const float *,size_t);
int32_t bs_pcm_frames(uint64_t);
int32_t bs_pcm_close(uint64_t);

typedef struct {
    uint32_t id;
    uint8_t config[2], log[8208];
    size_t used;
    uint64_t epoch, generation;
    int running;
} View;
static uint64_t audio;
static int active;

static int resume(View *v) {
    if (v->running || bs_window_suspended(v->id)) return 0;
    if (!active++) assert(!bs_pcm_pause(audio,0));
    v->running=1;
    v->generation++;
    v->epoch=bs_window_now_ns();
    return 1;
}

static void deliver(View *v,int kind,int code,uint64_t stamp) {
    if (!v->running || (kind!=1 && kind!=4)) return;
    v->used=pulse_append(v->log,sizeof v->log,v->config,2,kind,code,stamp);
    assert(v->used);
    if (kind==4) {
        v->running=0;
        if (!--active) assert(bs_pcm_reset(audio)>=0);
    }
}

static void pump(View *views) {
    int32_t w[6];
    uint64_t stamp;
    while ((stamp=bs_window_poll_any(w,6))) {
        for (int i=0;i<2;i++)
            if ((uint32_t)w[5]==views[i].id) deliver(&views[i],w[0],w[1],stamp-1);
    }
}
static void event(uint32_t type,View *v) {
    SDL_Event e={.type=type};
    if (type==SDL_KEYDOWN) {
        e.key.windowID=SDL_GetWindowID(bs_window_borrow(v->id));
        e.key.keysym.scancode=SDL_SCANCODE_K;
    }
    if (type==SDL_WINDOWEVENT) {
        e.window.windowID=SDL_GetWindowID(bs_window_borrow(v->id));
        e.window.event=SDL_WINDOWEVENT_FOCUS_LOST;
    }
    assert(SDL_PushEvent(&e)==1);
}
static int due(View *v,uint64_t generation,uint64_t now) {
    return v->running && generation==v->generation && pulse_beat(v->config,2,v->epoch,now)>0;
}
int main(void) {
    View views[2]={0};
    for (int i=0;i<2;i++) {
        views[i].config[0]='K';
        views[i].config[1]='4';
        views[i].used=pulse_begin(views[i].log,sizeof views[i].log);
        views[i].id=bs_window_open(240,160);
        assert(views[i].id);
    }
    pump(views);
    audio=bs_pcm_open();
    assert(audio && resume(views) && resume(views+1));
    const float silence[2048]={0};
    for (int i=0;i<16;i++) {
        uint64_t stale=views->generation;
        event(SDL_KEYDOWN,views);
        event(SDL_WINDOWEVENT,views);
        pump(views);
        assert(!views->running && views[1].running && bs_pcm_state(audio)==2);
        assert(!bs_pcm_submit(audio,silence,2048));
        event(SDL_APP_WILLENTERBACKGROUND,NULL);
        pump(views);
        assert(!active && !resume(views) && bs_pcm_state(audio)==1 && !bs_pcm_frames(audio));
        event(SDL_APP_DIDENTERFOREGROUND,NULL);
        pump(views);
        assert(!active && bs_pcm_state(audio)==1);
        assert(resume(views) && resume(views+1));
        assert(!due(views,stale,views->epoch+1000000000));
        assert(!due(views,views->generation,views->epoch));
        assert(due(views,views->generation,views->epoch+250000000));
    }
    uint32_t out[3];
    assert(pulse_score(views->config,2,views->log,views->used,0,out,3)==1);
    assert(out[0]==16 && out[1]==16 && !out[2]);
    assert(!bs_pcm_close(audio));
    for (int i=0;i<2;i++) bs_window_close(views[i].id);
    puts("SDL dummy: 16 pauses, held-key releases, shared PCM resets and explicit resumes");
}
