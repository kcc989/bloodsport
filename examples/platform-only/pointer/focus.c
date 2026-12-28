// Run in private SDL/X11 or nested Weston. Compare delivered records with
// live SDL state without converting a stale activation into record permission.
#include <assert.h>
#include <stdio.h>
#include <string.h>
#include <SDL2/SDL.h>
#include "window.h"

typedef struct {
    uint32_t id;
    int gained, lost, armed;
} View;

static int active(View *v) {
    int32_t m[12];
    SDL_Window *w=bs_window_borrow(v->id);
    assert(w && bs_window_metrics(v->id,m,12));
    int keyboard=SDL_GetKeyboardFocus()==w;
    int flag=(SDL_GetWindowFlags(w)&SDL_WINDOW_INPUT_FOCUS)!=0;
    assert(keyboard==flag);
    assert(m[9]==(keyboard && !bs_window_suspended(v->id)));
    return m[9];
}

static void cancel(View *v) {
    v->armed=0;
    if (bs_window_pointer_state(v->id)&2) assert(bs_window_capture(v->id,0));
}

static void poll(View *a, View *b) {
    int32_t w[6];
    while (bs_window_poll_any(w,6)) {
        View *v=(uint32_t)w[5]==a->id ? a : b;
        assert(v && (uint32_t)w[5]==v->id);
        if (w[0]==5) v->gained++;
        if (w[0]==4) { v->lost++; cancel(v); }
    }
    if (!active(a)) cancel(a);
    if (b && !active(b)) cancel(b);
}

static void settle(View *a,View *b) {
    for (int i=0;i<30;i++) {
        poll(a,b);
        SDL_Delay(5);
    }
}

static View open_view(void) {
    View v={.id=bs_window_open(260,160)};
    assert(v.id);
    SDL_Window *window=bs_window_borrow(v.id);
    assert(SDL_GetWindowSurface(window) && SDL_UpdateWindowSurface(window)==0);
    return v;
}

int main(void) {
    View a=open_view();
    int x11=!strcmp(SDL_GetCurrentVideoDriver(),"x11");
    if (x11) assert(!SDL_SetWindowInputFocus(bs_window_borrow(a.id)));
    settle(&a,NULL);
    int initial=active(&a);
    a.armed=initial;
    View b=open_view();
    if (x11) assert(!SDL_SetWindowInputFocus(bs_window_borrow(b.id)));
    settle(&a,&b);
    int handoff=active(&b);
    assert(!(handoff && active(&a)));
    if (handoff) assert(!a.armed && !b.armed);
    if (x11) {
        assert(initial && handoff && a.lost && b.gained);
        b.armed=1;
        assert(bs_window_capture(b.id,1));
        int before=b.lost;
        // Force a queue gap in this disposable process. SDL updates its
        // keyboard owner, but the application never receives the blur.
        assert(!SDL_SetWindowInputFocus(bs_window_borrow(a.id)));
        for (int i=0;i<100 && !active(&a);i++) { SDL_PumpEvents(); SDL_Delay(5); }
        SDL_FlushEvent(SDL_WINDOWEVENT);
        assert(active(&a) && !active(&b));
        poll(&a,&b);
        assert(!b.armed && b.lost==before && !(bs_window_pointer_state(b.id)&2));
        a.armed=1;
        assert(bs_window_capture(a.id,1));
        cancel(&a);
        assert(!a.armed && !SDL_GetRelativeMouseMode() && active(&a));
    }
    cancel(&a);
    cancel(&b);
    printf("%s initial=%d peer=%d focus=%d/%d blur=%d/%d\n",
        SDL_GetCurrentVideoDriver(),initial,handoff,a.gained,b.gained,a.lost,b.lost);
    bs_window_close(b.id);
    bs_window_close(a.id);
}
