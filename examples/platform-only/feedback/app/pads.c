// Isolated SDL 2.24+ virtual device callbacks. Refuse any existing joystick.
#include <SDL2/SDL.h>
#include <stdio.h>
static int first = -1, second = -1, calls;
static Uint16 strong, weak;
static int SDLCALL pulse(void *user, Uint16 low, Uint16 high) {
    (void)user;
    ++calls;
    strong = low;
    weak = high;
    return 0;
}
uint32_t probe_attach(uint32_t *out, size_t len) {
    if (len!=2 || SDL_NumJoysticks()!=(first<0 ? 0 : 1)) return 0;
    SDL_VirtualJoystickDesc pad = {0};
    pad.version = SDL_VIRTUAL_JOYSTICK_DESC_VERSION;
    pad.type = SDL_JOYSTICK_TYPE_GAMECONTROLLER;
    pad.naxes = 6;
    pad.nbuttons = 15;
    if (first<0) first = SDL_JoystickAttachVirtualEx(&pad);
    pad.Rumble = pulse;
    second = SDL_JoystickAttachVirtualEx(&pad);
    if (first<0 || second<0) return 0;
    out[0] = SDL_JoystickGetDeviceInstanceID(first);
    out[1] = SDL_JoystickGetDeviceInstanceID(second);
    return 1;
}
uint32_t probe_verify(uint32_t stage) {
    fprintf(stderr,"stage %u, callbacks %d, motors %u %u\n",stage,calls,strong,weak);
    if (stage%2 ? (strong!=42000 || weak!=777) : (strong || weak)) return 0;
    if (stage==3 || stage==4) {
        SDL_Event e = {0};
        e.type = stage==3 ? SDL_APP_WILLENTERBACKGROUND : SDL_APP_DIDENTERFOREGROUND;
        return SDL_PushEvent(&e)==1;
    }
    if (stage==5) return SDL_JoystickIsVirtual(second) && !SDL_JoystickDetachVirtual(second);
    return 1;
}
