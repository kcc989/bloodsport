// Exercise the installed SDL adapter and the exact Blood action function used by WASM.
#include <SDL2/SDL.h>
#include <assert.h>
#include <stdio.h>
#include "window.h"
#include "pulse.h"

static uint64_t owner[2];
static unsigned presses, releases;

static void drain(uint32_t id) {
    int32_t words[5];
    SDL_JoystickUpdate();
    while (bs_window_poll(id, words, 5)) {
        uint64_t device = (uint32_t)words[3] | ((uint64_t)(uint32_t)words[4] << 32);
        int tag = pulse_action(owner, 2, SDL_SCANCODE_K, words[0], words[1], device);
        if (tag == 1) ++presses;
        if (tag == 2) ++releases;
    }
}

int main(void) {
    uint32_t id = bs_window_open(360,740);
    assert(id);
    drain(id);
    int index = SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER,6,15,0);
    assert(index>=0);
    SDL_Joystick *pad = SDL_JoystickOpen(index);
    assert(pad);
    drain(id);
    SDL_Event touch = {.tfinger={.type=SDL_FINGERDOWN,.touchId=1,.fingerId=0x100000007LL,
        .windowID=SDL_GetWindowID(bs_window_borrow(id)),.x=.5f,.y=.5f}};
    assert(SDL_PushEvent(&touch)==1);
    drain(id);
    assert(presses==1 && !releases && owner[1]==0x100000007ULL);
    touch.type=SDL_FINGERUP;
    assert(SDL_PushEvent(&touch)==1);
    drain(id);
    assert(!SDL_JoystickSetVirtualButton(pad,SDL_CONTROLLER_BUTTON_A,1));
    drain(id);
    assert(presses==2 && releases==1);
    SDL_JoystickClose(pad);
    assert(!SDL_JoystickDetachVirtual(index));
    drain(id);
    assert(presses==2 && releases==2 && !owner[0]);
    bs_window_close(id);
    puts("SDL injected touch and virtual controller removal produced two complete presses");
}
