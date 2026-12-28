#include <assert.h>
#include <inttypes.h>
#include <stdio.h>
#include <SDL2/SDL.h>
#include "pair.h"
#include "window.h"

static uint32_t target;
static void finger(uint32_t kind, int id, int x, int y, int extent) {
    SDL_Event e = {.tfinger={.type=kind,.windowID=target,.touchId=1,.fingerId=id,
                             .x=(float)x/extent,.y=(float)y/extent}};
    assert(SDL_PushEvent(&e)==1);
}

static void window_event(uint8_t kind) {
    SDL_Event e = {.window={.type=SDL_WINDOWEVENT,.windowID=target,.event=kind,.data1=128,.data2=128}};
    assert(SDL_PushEvent(&e)==1);
}

int main(int argc,char **argv) {
    (void)argv;
    uint8_t log[2065];
    if (argc==2) {
        size_t used=fread(log,1,sizeof log,stdin);
        assert(used>=16 && used<=2064);
        for (unsigned n=1;n<=(used-16)/32;n++) {
            int64_t out[6]={0};
            int state=bs_pair_seek(log,used,n,7,9,out,6);
            assert(state>=0);
            printf("%d",state);
            if (state==2) for (int i=0;i<6;i++) printf(" %" PRId64,out[i]);
            puts("");
        }
        return 0;
    }
    uint32_t id=bs_window_open(256,256);
    assert(id && bs_pair_begin(log,2064));
    target=SDL_GetWindowID(bs_window_borrow(id));
    int32_t w[6];
    while (bs_window_poll_any(w,6)) {}
    finger(SDL_FINGERDOWN,7,32,64,256);
    finger(SDL_FINGERDOWN,9,96,64,256);
    finger(SDL_FINGERMOTION,7,64,32,256);
    finger(SDL_FINGERMOTION,9,64,160,256);
    window_event(SDL_WINDOWEVENT_SIZE_CHANGED);
    finger(SDL_FINGERMOTION,7,32,16,128);
    finger(SDL_FINGERMOTION,9,32,80,128);
    finger(SDL_FINGERMOTION,7,48,32,128);
    finger(SDL_FINGERMOTION,9,48,96,128);
    finger(SDL_FINGERUP,7,48,32,128);
    finger(SDL_FINGERDOWN,7,48,32,128);
    window_event(SDL_WINDOWEVENT_FOCUS_LOST);
    uint64_t stamp;
    size_t used=16;
    while ((stamp=bs_window_poll_any(w,6))) {
        assert((uint32_t)w[5]==id);
        used=bs_pair_push(log,2064,w[0],w[1],w[2],(uint32_t)w[3],stamp-1);
        assert(used);
    }
    assert(used==16+12*32 && fwrite(log,1,used,stdout)==used);
    bs_window_close(id);
}
