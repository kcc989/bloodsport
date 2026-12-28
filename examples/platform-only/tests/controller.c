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
    int32_t snapshot[12] = {0};
    assert(!bs_window_metrics(id, snapshot, 11));
    assert(!bs_window_metrics(id, NULL, 12));
    assert(bs_window_metrics(id, snapshot, 12));
    int32_t monitor[7];
    assert(bs_window_monitor(id, -1, monitor, 7) == 1);
    assert(monitor[0] == snapshot[0] && monitor[1] == snapshot[1]);
    assert(bs_window_monitor(id, monitor[0], monitor, 7) == 1);
    assert(bs_window_monitor(id, monitor[1], monitor, 7) == -2);
    assert(bs_window_monitor(id, -2, monitor, 7) == -2);
    assert(bs_window_monitor(id, 0, monitor, 6) == -1);
    assert(snapshot[0] >= 0 && snapshot[0] < snapshot[1]);
    assert(snapshot[5] == 320 && snapshot[6] == 240);
    assert(bs_window_hide_cursor(id, 1));
    assert(bs_window_metrics(id, snapshot, 12) && snapshot[11] == 1);
    assert(bs_window_hide_cursor(id, 0));
    assert(bs_window_metrics(id, snapshot, 12) && snapshot[11] == 0);
    assert(!bs_window_fullscreen(id, 2));
    uint32_t ids[8] = {99};
    assert(bs_window_controllers(id, ids, 8) == 0);
    int index = SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER, 6, 15, 0);
    assert(index >= 0);
    SDL_Joystick *stick = SDL_JoystickOpen(index);
    assert(stick && drain(id, 17, 0, 0) == 1);
    assert(bs_window_controllers(id, ids, 0) == 1 && ids[0] == 99);
    assert(bs_window_controllers(id, ids, 8) == 1 && ids[0] == (uint32_t)SDL_JoystickInstanceID(stick));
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
    assert(bs_window_controllers(id, ids, 8) == 0);
    // Detach while held during suspension. Both windows receive lifecycle
    // events even when button delivery is suppressed. Require a fresh ID.
    uint32_t other = bs_window_open(160, 120);
    assert(other);
    uint32_t old = ids[0];
    index = SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER, 6, 15, 0);
    assert(index >= 0);
    stick = SDL_JoystickOpen(index);
    assert(stick && drain(id,17,0,0)==1 && drain(other,17,0,0)==1);
    assert(bs_window_controllers(other,ids,8)==1 && ids[0]!=old);
    SDL_Event pause = {.type=SDL_APP_WILLENTERBACKGROUND};
    assert(SDL_PushEvent(&pause)==1);
    assert(drain(id,4,0,0)==1 && drain(other,4,0,0)==1);
    assert(SDL_JoystickSetVirtualButton(stick,0,1)==0);
    SDL_JoystickUpdate();
    assert(drain(id,15,0,0)==0 && drain(other,15,0,0)==0);
    SDL_JoystickClose(stick);
    assert(SDL_JoystickDetachVirtual(index)==0);
    assert(drain(id,18,0,0)==1 && drain(other,18,0,0)==1);
    assert(bs_window_controllers(id,ids,8)==0 && bs_window_controllers(other,ids,8)==0);
    bs_window_close(other);
    bs_window_close(id);
    assert(bs_window_controllers(id, ids, 8) == -4);
    assert(!bs_window_devices(id));
    assert(bs_window_monitor(id, -1, monitor, 7) == -1);
    assert(!bs_window_metrics(id, snapshot, 12));
    assert(!bs_window_hide_cursor(id, 1));
    assert(!bs_window_fullscreen(id, 1));
    assert(bs_window_request_fullscreen(id, 1)==-4);
    bs_window_close(id);
    return 0;
}
