// Keep one SDL view alive while repeatedly replacing its peer.
#include <assert.h>
#include <stdio.h>
#include <SDL2/SDL.h>
#include "window.h"
#include "pulse.h"

static void key(uint32_t id) {
    SDL_Event e={.key={.type=SDL_KEYDOWN,.windowID=SDL_GetWindowID(bs_window_borrow(id))}};
    e.key.keysym.scancode=SDL_SCANCODE_K;
    assert(SDL_PushEvent(&e)==1);
}

int main(void) {
    const uint8_t cfg[]={'K','4'};
    uint8_t log[8208];
    size_t used=pulse_begin(log,sizeof log);
    uint32_t stable=bs_window_open(240,160);
    assert(stable && used);
    int32_t words[6];
    while (bs_window_poll_any(words,6)) {}
    for (int i=0;i<64;++i) {
        uint32_t old=bs_window_open(160,120);
        assert(old);
        key(old);
        key(stable);
        bs_window_close(old);
        uint32_t next=bs_window_open(160,120);
        assert(next && old!=next && !bs_window_borrow(old));
        uint64_t stamp;
        int seen=0;
        while ((stamp=bs_window_poll_any(words,6))) {
            if (words[0]!=1) continue;
            assert((uint32_t)words[5]==stable);
            used=pulse_append(log,sizeof log,cfg,2,words[0],words[1],stamp-1);
            assert(used && ++seen==1);
        }
        assert(seen==1);
        bs_window_close(next);
    }
    uint32_t out[3];
    assert(used==16+64*32 && pulse_score(cfg,2,log,used,0,out,3)==1);
    assert(out[0]==1 && out[1]==0 && out[2]==1);
    bs_window_close(stable);
    puts("SDL dummy: 64 stale window IDs rejected, 64 peer key events delivered");
}
