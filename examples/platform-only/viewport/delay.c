// Synthetic input through SDL's real queue. No desktop or devices needed.
#include <assert.h>
#include <stdio.h>
#include <SDL2/SDL.h>
#include "view.h"
#include "window.h"

static Uint32 target;

static void push(SDL_Event event) {
    if (event.type == SDL_WINDOWEVENT) event.window.windowID = target;
    else if (event.type == SDL_MOUSEMOTION) event.motion.windowID = target;
    else if (event.type == SDL_FINGERDOWN || event.type == SDL_FINGERUP)
        event.tfinger.windowID = target;
    else event.button.windowID = target;
    assert(SDL_PushEvent(&event) == 1);
}

int main(void) {
    uint32_t peer = bs_window_open(200,100), id = bs_window_open(400,300);
    assert(peer && id);
    target = SDL_GetWindowID(bs_window_borrow(id));
    int32_t ev[11], out[3];
    while (bs_window_poll_any(ev,6)) {}
    push((SDL_Event){.button={.type=SDL_MOUSEBUTTONDOWN,.button=1,.x=160,.y=150}});
    push((SDL_Event){.tfinger={.type=SDL_FINGERDOWN,.touchId=1,.fingerId=7,.x=.5f,.y=.5f}});
    for (int i=0; i<510; ++i)
        push((SDL_Event){.motion={.type=SDL_MOUSEMOTION,.x=i%400,.y=150}});
    push((SDL_Event){.window={.type=SDL_WINDOWEVENT,.event=SDL_WINDOWEVENT_SIZE_CHANGED,
                              .data1=800,.data2=600}});
    push((SDL_Event){.tfinger={.type=SDL_FINGERUP,.touchId=1,.fingerId=7,.x=.5f,.y=.5f}});
    push((SDL_Event){.button={.type=SDL_MOUSEBUTTONUP,.button=1,.x=600,.y=300}});
    push((SDL_Event){.window={.type=SDL_WINDOWEVENT,.event=SDL_WINDOWEVENT_FOCUS_LOST}});
    assert(!bs_window_poll(peer,ev,5));
    uint64_t stats[5], last = 0;
    assert(bs_window_pressure(id,stats,5) && stats[1]==512 && stats[3]==1);
    assert(!bs_window_poll_located(ev,10,NULL,0,0));
    for (int i=0; i<516; ++i) {
        uint64_t stamp = bs_window_poll_located(ev,11,NULL,0,0);
        assert(stamp && stamp>=last && (uint32_t)ev[5]==id);
        last = stamp;
        if (i==512 || i==515) {
            assert(ev[0]==(i==512 ? 6 : 4) && !ev[9] && !ev[10]);
            continue;
        }
        assert(ev[0]==(i==0 ? 9 : i==1 ? 11 : i==513 ? 13 : i==514 ? 10 : 3));
        assert(ev[9]==(i<512 ? 400 : 800) && ev[10]==(i<512 ? 300 : 600));
        if (ev[0]==3) assert(ev[7]==(i-2)%400);
        assert(bs_view_delay(ev+7,4,out,3));
        printf("%d %d %d %d %d %d %d %d\n",ev[0],ev[7],ev[8],ev[9],ev[10],out[0],out[1],out[2]);
    }
    assert(!bs_window_poll_located(ev,11,NULL,0,0));
    bs_window_close(id);
    bs_window_close(peer);
}
