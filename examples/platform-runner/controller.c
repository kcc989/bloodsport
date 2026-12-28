// SDL 2.0.14+ virtual gamepads, isolated X11. Emit routed records for Blood replay.
#include <SDL2/SDL.h>
#include <assert.h>
#include <stdio.h>
#include <inttypes.h>
#include "window.h"

static uint32_t north, south;
static void drain(void) {
    int32_t w[6];
    uint64_t t;
    SDL_JoystickUpdate();
    while ((t = bs_window_poll_any(w, 6))) {
        assert((uint32_t)w[5] == north || (uint32_t)w[5] == south);
        printf("%" PRIu64 " %u %u %d %d %d\n",t-1,(unsigned)w[3],
               (uint32_t)w[5] == north ? 1u : 2u,w[0],w[1],w[2]);
    }
}

static void focus(uint32_t id) {
    SDL_Window *w = bs_window_borrow(id);
    assert(w && SDL_SetWindowInputFocus(w) == 0);
    for (int i=0; i<20 && SDL_GetKeyboardFocus()!=w; ++i) {
        SDL_Delay(5);
        drain();
    }
    drain();
    assert(SDL_GetKeyboardFocus()==w);
}

static void claim(SDL_Joystick *pad) {
    assert(!SDL_JoystickSetVirtualButton(pad,SDL_CONTROLLER_BUTTON_START,1));
    drain();
    assert(!SDL_JoystickSetVirtualButton(pad,SDL_CONTROLLER_BUTTON_START,0));
    drain();
}

static void axis(SDL_Joystick *pad, int value) {
    assert(!SDL_JoystickSetVirtualAxis(pad,0,value));
    drain();
}

int main(void) {
    north = bs_window_open(256,180);
    south = bs_window_open(256,180);
    assert(north && south);
    focus(north);
    int a = SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER,6,15,0);
    int b = SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER,6,15,0);
    assert(a>=0 && b>a);
    SDL_Joystick *first=SDL_JoystickOpen(a), *second=SDL_JoystickOpen(b);
    assert(first && second);
    drain();
    uint32_t ids[8];
    assert(bs_window_controllers(north,ids,8)==2);
    claim(first);
    axis(second,30000);
    axis(second,0);
    axis(first,4095);
    axis(first,18431);
    axis(first,18432);
    claim(second);
    axis(first,0);
    axis(first,30000);
    axis(second,22000);
    focus(south);
    claim(second);
    SDL_Event event = {0};
    event.type=SDL_MOUSEBUTTONDOWN;
    event.button.windowID=SDL_GetWindowID(bs_window_borrow(south));
    event.button.button=SDL_BUTTON_LEFT;
    assert(SDL_PushEvent(&event)==1);
    drain();
    assert(!SDL_JoystickSetVirtualButton(second,SDL_CONTROLLER_BUTTON_A,1));
    drain();
    SDL_JoystickClose(second);
    assert(!SDL_JoystickDetachVirtual(b));
    drain();
    assert(bs_window_controllers(south,ids,8)==1);
    SDL_JoystickClose(first);
    assert(!SDL_JoystickDetachVirtual(a));
    drain();
    assert(!bs_window_controllers(south,ids,8));
    bs_window_close(north);
    bs_window_close(south);
    assert(bs_window_controllers(south,ids,8)==-4);
    return 0;
}
