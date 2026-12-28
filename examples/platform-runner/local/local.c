#include <SDL2/SDL.h>
#include <assert.h>
#include <stdio.h>
#include "window.h"
#include "runner.h"

static uint8_t raw[4112];
static size_t used;
static uint32_t window;

static void drain(void) {
    int32_t w[6];
    uint64_t t;
    SDL_JoystickUpdate();
    while ((t = bs_window_poll_any(w,6))) {
        if ((uint32_t)w[5] != window) continue;
        if (w[0]!=4 && w[0]!=7 && (w[0]<15 || w[0]>18)) continue;
        used = bs_runner_event(raw,sizeof raw,1,w[0],w[1],w[2],(uint32_t)w[3],t-1);
        assert(used);
    }
}

static void report(void) {
    drain();
    uint32_t out[6];
    assert(bs_runner_local(raw,used,out,6));
    printf("%u %u %u %u %u %u\n",out[0],out[1],out[2],out[3],out[4],out[5]);
}

static void join(SDL_Joystick *pad, int button) {
    assert(!SDL_JoystickSetVirtualButton(pad,button,1));
    drain();
    assert(!SDL_JoystickSetVirtualButton(pad,button,0));
    drain();
}

static SDL_Joystick *connect_pad(void) {
    int index = SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER,6,15,0);
    assert(index>=0);
    SDL_Joystick *pad = SDL_JoystickOpen(index);
    assert(pad);
    drain();
    return pad;
}

static void disconnect_pad(SDL_Joystick *pad) {
    SDL_JoystickID id = SDL_JoystickInstanceID(pad);
    int index = 0;
    while (index<SDL_NumJoysticks() && SDL_JoystickGetDeviceInstanceID(index)!=id) ++index;
    assert(index<SDL_NumJoysticks() && SDL_JoystickIsVirtual(index));
    SDL_JoystickClose(pad);
    assert(!SDL_JoystickDetachVirtual(index));
    drain();
}

static void focus(uint32_t id) {
    SDL_Window *w = bs_window_borrow(id);
    assert(w && !SDL_SetWindowInputFocus(w));
    for (int i=0;i<20 && SDL_GetKeyboardFocus()!=w;++i) {
        SDL_Delay(5);
        drain();
    }
    drain();
    assert(SDL_GetKeyboardFocus()==w);
}

int main(void) {
    used = bs_runner_begin(raw,sizeof raw);
    window = bs_window_open(320,200);
    uint32_t other = bs_window_open(160,100);
    assert(used);
    if (!window || !other) {
        fprintf(stderr,"Opening SDL windows failed: %s\n", SDL_GetError());
        return 1;
    }
    focus(window);
    SDL_Joystick *a = connect_pad(), *b = connect_pad();
    join(a,SDL_CONTROLLER_BUTTON_START);
    join(a,SDL_CONTROLLER_BUTTON_BACK);
    join(b,SDL_CONTROLLER_BUTTON_BACK);
    assert(!SDL_JoystickSetVirtualButton(a,0,1));
    assert(!SDL_JoystickSetVirtualButton(b,1,1));
    report();
    join(b,SDL_CONTROLLER_BUTTON_START);
    report();
    disconnect_pad(a);
    report();
    a = connect_pad();
    assert(!SDL_JoystickSetVirtualButton(a,0,1));
    report();
    assert(!SDL_JoystickSetVirtualButton(a,0,0));
    drain();
    join(a,SDL_CONTROLLER_BUTTON_START);
    assert(!SDL_JoystickSetVirtualButton(a,0,1));
    report();
    focus(other);
    report();
    disconnect_pad(a);
    disconnect_pad(b);
    bs_window_close(window);
    bs_window_close(other);
}
