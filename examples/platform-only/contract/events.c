// Xvfb owns the display. Inject a logical 'a' on physical Q and explicit
// text separately so the test does not depend on an installed XKB layout.
#include <assert.h>
#include <SDL2/SDL.h>
#include <string.h>
#include <stdio.h>
#include "window.h"

static int32_t w[11];
static uint8_t bytes[64];
static int next(int kind) {
    for (int i=0;i<3;i++) while (bs_window_poll_located(w,11,bytes,sizeof bytes,1))
        if (w[0]==kind) return 1;
    return 0;
}

int main(void) {
    uint32_t id=bs_window_open(320,200);
    SDL_Window *window=bs_window_borrow(id);
    assert(window && !SDL_SetWindowInputFocus(window));
    for (int i=0;i<100 && SDL_GetKeyboardFocus()!=window;i++) {
        SDL_PumpEvents();
        SDL_Delay(5);
    }
    assert(bs_window_text(id,1));
    next(-1);
    // Run only on the private Xvfb created by run.sh.
    assert(getenv("PLATFORM_XVFB") && !strcmp(getenv("PLATFORM_XVFB"),getenv("DISPLAY")));
    const uint8_t sample[]="BS ✓";
    assert(bs_window_clip_write(id,sample,sizeof sample-1)==5);
    assert(bs_window_clip_write(id,sample,sizeof sample)==-2);
    bytes[0]=99;
    assert(bs_window_clip_read(id,bytes,1)==-21 && bytes[0]==99);
    assert(bs_window_clip_read(id,bytes,sizeof bytes)==5 && !memcmp(bytes,sample,5));
    for (int i=0;i<2;i++) {
        SDL_Event drop={.drop={.type=i ? SDL_DROPTEXT : SDL_DROPFILE,
            .windowID=SDL_GetWindowID(window),.file=SDL_strdup("unselected.txt")}};
        assert(drop.drop.file && SDL_PushEvent(&drop)==1);
    }
    assert(!next(20));
    assert(bs_window_clip_read(id,bytes,sizeof bytes)==5 && !memcmp(bytes,sample,5));
    uint32_t owner=SDL_GetWindowID(window);
    SDL_Event key={.key={.type=SDL_KEYDOWN,.windowID=owner}};
    key.key.keysym.scancode=SDL_SCANCODE_Q;
    key.key.keysym.sym=SDLK_a;
    assert(SDL_PushEvent(&key)==1 && next(1) && w[1]==20);
    SDL_Event text={.text={.type=SDL_TEXTINPUT,.windowID=owner}};
    strcpy(text.text.text,"aé");
    assert(SDL_PushEvent(&text)==1);
    bytes[0]=99;
    uint64_t stamp=0;
    for(int i=0;i<10 && !stamp;i++) stamp=bs_window_poll_located(w,11,bytes,1,1);
    assert(stamp && w[0]==23 && w[6]==3 && bytes[0]==99);
    assert(bs_window_poll_located(w,11,bytes,sizeof bytes,1)==stamp);
    assert(w[0]==20 && w[6]==3 && !memcmp(bytes,"aé",3));
    assert(bs_window_text(id,0));
    assert(SDL_PushEvent(&text)==1 && !next(20));
    SDL_Event wheel={.wheel={.type=SDL_MOUSEWHEEL,.windowID=owner,.preciseX=.5f,.preciseY=1.25f}};
    assert(SDL_PushEvent(&wheel)==1 && next(27) && w[1]==128 && w[2]==-320);
    wheel.wheel.direction=SDL_MOUSEWHEEL_FLIPPED;
    assert(SDL_PushEvent(&wheel)==1 && next(27) && w[1]==-128 && w[2]==320);
    for (int i=0;i<4;i++) {
        int button=i%2 ? SDL_BUTTON_RIGHT : SDL_BUTTON_LEFT;
        SDL_Event e={.button={.type=i<2 ? SDL_MOUSEBUTTONDOWN : SDL_MOUSEBUTTONUP,
            .windowID=owner,.button=button,.x=32,.y=24}};
        assert(SDL_PushEvent(&e)==1 && next(i<2 ? 9 : 10) && w[1]==button);
        assert(w[7]==32 && w[8]==24 && w[9]==320 && w[10]==200);
    }
    int index=SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER,6,15,0);
    assert(index>=0 && next(17));
    SDL_Joystick *stick=SDL_JoystickOpen(index);
    assert(stick && !SDL_JoystickSetVirtualAxis(stick,0,-32768));
    SDL_JoystickUpdate();
    assert(next(14) && w[1]==0 && w[2]==-32767);
    assert(!SDL_JoystickSetVirtualButton(stick,SDL_CONTROLLER_BUTTON_LEFTSHOULDER,1));
    SDL_JoystickUpdate();
    assert(next(15) && w[1]==4);
    SDL_JoystickClose(stick);
    assert(!SDL_JoystickDetachVirtual(index) && next(18));
    bs_window_close(id);
    assert(bs_window_controllers(id,NULL,0)==-4 && !bs_window_text(id,1));
    assert(bs_window_clip_write(id,sample,5)==-5 && bs_window_clip_read(id,bytes,1)==-5);
    puts("SDL text, wheel, chord and virtual controller passed");
}
