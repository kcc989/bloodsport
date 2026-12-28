// One SDL queue, two window FIFOs. Simulate focus and relative mode on dummy.
#include <assert.h>
#include <stdio.h>
#include <SDL2/SDL.h>
static SDL_Window *focused;
static SDL_Window *test_focus(void) { return focused; }
static int relative(SDL_bool enabled) { (void)enabled; return 0; }
#define SDL_SetRelativeMouseMode relative
#define SDL_GetKeyboardFocus test_focus
#include "../../../backends/platform-native/window.c"

enum { GROUPS = 2048, COUNT = GROUPS*5+5 };
static uint32_t target;
typedef struct { uint64_t stamp, delay; int32_t tag,a,b; uint32_t device; } Row;
static Row rows[COUNT];

static void edge(Uint32 type, Uint8 focus) {
    SDL_Event e = {.type=type};
    if (type==SDL_WINDOWEVENT) {
        e.window.windowID=target;
        e.window.event=focus;
    } else {
        e.key.windowID=target;
        e.key.keysym.scancode=44;
    }
    assert(SDL_PushEvent(&e)==1);
}

int main(void) {
    uint32_t a=bs_window_open(320,240), b=bs_window_open(320,240);
    assert(a && b);
    focused=bs_window_borrow(b);
    target=SDL_GetWindowID(focused);
    int32_t words[11];
    while (bs_window_poll_any(words,6)) {}
    assert(bs_window_capture(b,1));
    uint64_t start=SDL_GetPerformanceCounter();
    edge(SDL_KEYDOWN,0);
    for (int i=0;i<GROUPS;i++) {
        if (i==GROUPS/2) {
            edge(SDL_WINDOWEVENT,SDL_WINDOWEVENT_FOCUS_LOST);
            edge(SDL_WINDOWEVENT,SDL_WINDOWEVENT_FOCUS_GAINED);
            edge(SDL_KEYDOWN,0);
        }
        for (int j=0;j<4;j++) {
            SDL_Event e={.type=SDL_MOUSEMOTION};
            e.motion.windowID=target;
            e.motion.xrel=j-1;
            e.motion.yrel=-2;
            e.motion.x=(4*i+j)%320;
            e.motion.y=i%240;
            assert(SDL_PushEvent(&e)==1);
        }
        SDL_Event e={.type=SDL_CONTROLLERAXISMOTION};
        e.caxis.which=1;
        e.caxis.value=i%2 ? 32767 : -32767;
        assert(SDL_PushEvent(&e)==1);
    }
    edge(SDL_KEYUP,0);
    // Stalled peer reads cannot make the pump overwrite the target's FIFO.
    assert(!bs_window_poll(a,words,5));
    uint64_t q[5];
    assert(bs_window_pressure(b,q,5) && q[0]==512 && q[3]==1);
    for (int i=0;i<COUNT;i++) {
        uint64_t stamp=bs_window_poll_located(words,11,NULL,0,0);
        if (words[0]==3) {
            assert(words[7]==words[1] && words[8]==words[2] && words[9]==320 && words[10]==240);
        } else {
            assert(!words[7] && !words[8] && !words[9] && !words[10]);
        }
        assert(stamp && (uint32_t)words[5]==b);
        uint64_t now=bs_window_now_ns();
        assert(now>=stamp-1);
        rows[i]=(Row){stamp-1,now-(stamp-1),words[0],words[1],words[2],(uint32_t)words[3]};
    }
    uint64_t elapsed=SDL_GetPerformanceCounter()-start;
    assert(!bs_window_poll_any(words,6));
    fprintf(stderr,"SDL %d rows, peak %llu, blocked %llu, %.3f ms push+drain\n",
        COUNT,(unsigned long long)q[2],(unsigned long long)q[3],
        1000.0*elapsed/SDL_GetPerformanceFrequency());
    for (int i=0;i<COUNT;i++) {
        Row r=rows[i];
        printf("%llu %llu %d %d %d %u\n",(unsigned long long)r.stamp,
            (unsigned long long)r.delay,r.tag,r.a,r.b,r.device);
    }
    bs_window_close(b);
    bs_window_close(a);
}
