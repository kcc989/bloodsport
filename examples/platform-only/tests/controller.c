// Test through SDL's virtual controller API. No hardware required.
#include <assert.h>
#include "../../../backends/platform-native/window.c"

static int drain(uint32_t id, int tag, int a, int b) {
    int32_t words[5];
    int seen = 0;
    uint64_t stamp, previous = 0;
    while ((stamp = bs_window_poll(id, words, 5))) {
        assert(stamp >= previous);
        previous = stamp;
        if (words[0] == tag && words[1] == a && words[2] == b) ++seen;
    }
    return seen;
}

int main(void) {
    uint32_t id = bs_window_open(320, 240);
    assert(id && (bs_window_devices(id) & 1));
    int index = SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER, 6, 15, 0);
    assert(index >= 0);
    SDL_Joystick *stick = SDL_JoystickOpen(index);
    assert(stick && drain(id, 17, 0, 0) == 1);
    assert(SDL_JoystickSetVirtualAxis(stick, 1, -12000) == 0);
    SDL_JoystickUpdate();
    assert(drain(id, 14, 1, -12000) == 1);
    assert(SDL_JoystickSetVirtualButton(stick, 0, 1) == 0);
    SDL_JoystickUpdate();
    assert(drain(id, 15, 0, 0) == 1);
    assert(SDL_JoystickSetVirtualButton(stick, 0, 0) == 0);
    SDL_JoystickUpdate();
    assert(drain(id, 16, 0, 0) == 1);
    SDL_JoystickClose(stick);
    assert(SDL_JoystickDetachVirtual(index) == 0);
    assert(drain(id, 18, 0, 0) == 1);
    bs_window_close(id);
    assert(!bs_window_devices(id));
    bs_window_close(id);
    return 0;
}
