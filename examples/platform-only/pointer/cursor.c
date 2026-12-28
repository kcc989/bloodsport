// Run inside the same private X server as the pointer confinement demo.
#include <assert.h>
#include <stdio.h>
#include <SDL2/SDL.h>
#include "window.h"

static void pump(void) {
    int32_t words[6];
    while (bs_window_poll_any(words,6)) {}
}

static void focus(SDL_Window *w) {
    assert(SDL_SetWindowInputFocus(w)==0);
    for (int i=0;i<100 && SDL_GetKeyboardFocus()!=w;i++) {
        SDL_Delay(5);
        pump();
    }
    pump();
    assert(SDL_GetKeyboardFocus()==w);
}

static int visible(void) { return SDL_ShowCursor(SDL_QUERY)==SDL_ENABLE; }

int main(void) {
    if (SDL_InitSubSystem(SDL_INIT_VIDEO)) {
        fprintf(stderr,"SDL video initialization failed: %s\n",SDL_GetError());
        return 1;
    }
    SDL_Window *outside=SDL_CreateWindow("External",10,10,80,80,0);
    assert(outside);
    SDL_ShowCursor(SDL_ENABLE);
    uint32_t a=bs_window_open(320,200), b=bs_window_open(440,300);
    assert(a && b);
    focus(bs_window_borrow(a));
    assert(bs_window_hide_cursor(a,1) && !visible());
    assert(bs_window_hide_cursor(b,0) && !visible());
    assert(!(bs_window_pointer_state(b)&1));
    focus(bs_window_borrow(b));
    assert(visible());
    focus(bs_window_borrow(a));
    assert(!visible());
    SDL_SetWindowSize(bs_window_borrow(a),240,160);
    pump();
    assert(!visible());
    focus(outside);
    assert(visible());
    SDL_ShowCursor(SDL_DISABLE);
    focus(bs_window_borrow(b));
    assert(visible());
    assert(bs_window_restore_cursor(b) && !visible());
    assert(bs_window_pointer_state(b)&1);
    // External changes while active must survive release and focus handoff.
    assert(bs_window_hide_cursor(b,0) && visible());
    SDL_ShowCursor(SDL_DISABLE);
    assert(bs_window_restore_cursor(b) && !visible());
    SDL_ShowCursor(SDL_ENABLE);
    focus(bs_window_borrow(a));
    assert(!visible());
    bs_window_close(a);
    pump();
    assert(visible() && !bs_window_restore_cursor(a));
    focus(outside);
    assert(!SDL_SetRelativeMouseMode(SDL_TRUE));
    assert(!bs_window_capture(b,0) && SDL_GetRelativeMouseMode());
    assert(!SDL_SetRelativeMouseMode(SDL_FALSE));
    assert(bs_window_hide_cursor(b,1) && visible());
    assert(bs_window_restore_cursor(b));
    focus(bs_window_borrow(b));
    assert(visible());
    // Acquire with the same value, then let another client override it.
    assert(bs_window_hide_cursor(b,0));
    SDL_ShowCursor(SDL_DISABLE);
    bs_window_close(b);
    assert(!visible());
    SDL_ShowCursor(SDL_ENABLE);
    SDL_DestroyWindow(outside);
    SDL_QuitSubSystem(SDL_INIT_VIDEO);
    puts("SDL two-view visibility, external focus, resize, deferred restore and close passed");
}
