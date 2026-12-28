// Single owned SDL window. All calls run on the application main thread.
#include <SDL2/SDL.h>
#include "window.h"
#include <string.h>

static SDL_Window *window;
static uint64_t last_ms;
static int controllers;
static int initial_cursor;
static SDL_GameController *pads[8];

static void remove_pad(SDL_JoystickID id) {
    for (size_t i = 0; i < 8; ++i) {
        if (!pads[i]) continue;
        SDL_Joystick *stick = SDL_GameControllerGetJoystick(pads[i]);
        if (SDL_JoystickInstanceID(stick) != id) continue;
        SDL_GameControllerClose(pads[i]);
        pads[i] = NULL;
        break;
    }
}

static int valid(uint32_t id) {
    return window && SDL_GetWindowID(window) == id;
}

uint32_t bs_window_open(int32_t width, int32_t height) {
    if (window || width <= 0 || height <= 0) return 0;
    if (SDL_InitSubSystem(SDL_INIT_VIDEO)) return 0;
    window = SDL_CreateWindow("Bloodsport", SDL_WINDOWPOS_CENTERED, SDL_WINDOWPOS_CENTERED,
                              width, height, SDL_WINDOW_RESIZABLE);
    if (!window) {
        SDL_QuitSubSystem(SDL_INIT_VIDEO);
        return 0;
    }
    last_ms = 0;
    initial_cursor = SDL_ShowCursor(SDL_QUERY);
    controllers = SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER) == 0;
    return SDL_GetWindowID(window);
}

uint64_t bs_window_now_ns(void) { return SDL_GetTicks64() * 1000000ULL; }

uint32_t bs_window_capture(uint32_t id, uint32_t enabled) {
    return valid(id) && SDL_SetRelativeMouseMode(enabled ? SDL_TRUE : SDL_FALSE) == 0;
}

uint32_t bs_window_devices(uint32_t id) {
    if (!valid(id)) return 0;
    return (controllers ? 1u : 0u) | (SDL_GetNumTouchDevices() > 0 ? 2u : 0u) |
           (SDL_GetWindowDisplayIndex(window) >= 0 ? 4u : 0u) |
           (SDL_ShowCursor(SDL_QUERY) >= 0 ? 8u : 0u);
}

void bs_window_close(uint32_t id) {
    if (!valid(id)) return;
    if (initial_cursor >= 0) SDL_ShowCursor(initial_cursor);
    SDL_SetRelativeMouseMode(SDL_FALSE);
    for (size_t i = 0; i < 8; ++i) {
        if (pads[i]) SDL_GameControllerClose(pads[i]);
        pads[i] = NULL;
    }
    if (controllers) SDL_QuitSubSystem(SDL_INIT_GAMECONTROLLER);
    SDL_DestroyWindow(window);
    window = NULL;
    SDL_QuitSubSystem(SDL_INIT_VIDEO);
}

uint32_t bs_window_title(uint32_t id, const uint8_t *bytes, size_t n) {
    char title[256];
    if (!valid(id) || n >= sizeof title || (n && memchr(bytes, 0, n))) return 0;
    if (n) memcpy(title, bytes, n);
    title[n] = 0;
    SDL_SetWindowTitle(window, title);
    return 1;
}

// words = kind, a, b, device low/high. Return 0 for empty and timestamp + 1 otherwise.
// Lift SDL's wrapping millisecond timestamps into the current 64-bit epoch.
uint64_t bs_window_poll(uint32_t id, int32_t *words, size_t count) {
    if (!valid(id) || count < 5) return 0;
    SDL_Event e;
    while (SDL_PollEvent(&e)) {
        int32_t kind, a = 0, b = 0;
        uint64_t device = 0;
        switch (e.type) {
        case SDL_QUIT: kind = 7; break;
        case SDL_KEYDOWN:
        case SDL_KEYUP:
            if (e.key.windowID != id) continue;
            kind = e.type == SDL_KEYDOWN ? 1 : 2;
            a = e.key.keysym.scancode;
            break;
        case SDL_MOUSEMOTION:
            if (e.motion.windowID != id || e.motion.which == SDL_TOUCH_MOUSEID) continue;
            if (SDL_GetRelativeMouseMode()) {
                kind = 8;
                a = e.motion.xrel;
                b = e.motion.yrel;
            } else {
                kind = 3;
                a = e.motion.x;
                b = e.motion.y;
            }
            break;
        case SDL_MOUSEBUTTONDOWN:
        case SDL_MOUSEBUTTONUP:
            if (e.button.windowID != id || e.button.which == SDL_TOUCH_MOUSEID) continue;
            kind = e.type == SDL_MOUSEBUTTONDOWN ? 9 : 10;
            a = e.button.button;
            break;
        case SDL_FINGERDOWN:
        case SDL_FINGERMOTION:
        case SDL_FINGERUP: {
            if (e.tfinger.windowID != id || e.tfinger.touchId == SDL_MOUSE_TOUCHID) continue;
            int w, h;
            SDL_GetWindowSize(window, &w, &h);
            kind = e.type == SDL_FINGERDOWN ? 11 : e.type == SDL_FINGERMOTION ? 12 : 13;
            a = (int32_t)(e.tfinger.x * w);
            b = (int32_t)(e.tfinger.y * h);
            device = (uint64_t)e.tfinger.fingerId;
            break;
        }
        case SDL_CONTROLLERDEVICEADDED: {
            size_t i = 0;
            while (i < 8 && pads[i]) ++i;
            if (i == 8 || !(pads[i] = SDL_GameControllerOpen(e.cdevice.which))) continue;
            device = SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(pads[i]));
            kind = 17;
            break;
        }
        case SDL_CONTROLLERDEVICEREMOVED:
            device = e.cdevice.which;
            remove_pad(e.cdevice.which);
            kind = 18;
            break;
        case SDL_CONTROLLERAXISMOTION:
            if (e.caxis.axis >= 4) continue;
            kind = 14;
            a = e.caxis.axis;
            b = e.caxis.value == -32768 ? -32767 : e.caxis.value;
            device = e.caxis.which;
            break;
        case SDL_CONTROLLERBUTTONDOWN:
        case SDL_CONTROLLERBUTTONUP: {
            // SDL A through D-pad right mapped to Web standard button indices.
            static const int buttons[] = {0,1,2,3,8,16,9,10,11,4,5,12,13,14,15};
            if (e.cbutton.button >= sizeof buttons / sizeof *buttons) continue;
            kind = e.type == SDL_CONTROLLERBUTTONDOWN ? 15 : 16;
            a = buttons[e.cbutton.button];
            device = e.cbutton.which;
            break;
        }
        case SDL_WINDOWEVENT:
            if (e.window.windowID != id) continue;
            switch (e.window.event) {
            case SDL_WINDOWEVENT_FOCUS_LOST:
                SDL_SetRelativeMouseMode(SDL_FALSE);
                kind = 4;
                break;
            case SDL_WINDOWEVENT_FOCUS_GAINED: kind = 5; break;
            case SDL_WINDOWEVENT_SIZE_CHANGED:
                kind = 6;
                a = e.window.data1;
                b = e.window.data2;
                break;
            case SDL_WINDOWEVENT_CLOSE: kind = 7; break;
            default: continue;
            }
            break;
        default: continue;
        }
        words[0] = kind;
        words[1] = a;
        words[2] = b;
        words[3] = (int32_t)device;
        words[4] = (int32_t)(device >> 32);
        uint64_t now = SDL_GetTicks64();
        uint32_t age = (uint32_t)now - e.common.timestamp;
        uint64_t stamp = age <= now ? now - age : now;
        if (stamp > last_ms) last_ms = stamp;
        return last_ms * 1000000ULL + 1;
    }
    return 0;
}

uint32_t bs_window_metrics(uint32_t id, int32_t *words, size_t count) {
    if (!valid(id) || !words || count != 12) return 0;
    int index = SDL_GetWindowDisplayIndex(window);
    int displays = SDL_GetNumVideoDisplays();
    SDL_DisplayMode mode;
    if (index < 0 || index >= displays || SDL_GetCurrentDisplayMode(index, &mode)) return 0;
    uint32_t flags = SDL_GetWindowFlags(window);
    int w, h, pw, ph;
    SDL_GetWindowSize(window, &w, &h);
#if SDL_VERSION_ATLEAST(2, 26, 0)
    SDL_GetWindowSizeInPixels(window, &pw, &ph);
#else
    // Earlier SDL cannot query the framebuffer of a generic window.
    pw = ph = 0;
#endif
    if (flags & SDL_WINDOW_MINIMIZED) pw = ph = 0;
    const int32_t snapshot[] = {
        index, displays, mode.w, mode.h, mode.refresh_rate, w, h, pw, ph,
        !!(flags & SDL_WINDOW_INPUT_FOCUS), !!(flags & SDL_WINDOW_FULLSCREEN),
        SDL_GetRelativeMouseMode() || SDL_ShowCursor(SDL_QUERY) == SDL_DISABLE
    };
    memcpy(words, snapshot, sizeof snapshot);
    return 1;
}

uint32_t bs_window_fullscreen(uint32_t id, uint32_t enabled) {
    if (!valid(id) || enabled > 1) return 0;
    return SDL_SetWindowFullscreen(window, enabled ? SDL_WINDOW_FULLSCREEN_DESKTOP : 0) == 0;
}

uint32_t bs_window_hide_cursor(uint32_t id, uint32_t hidden) {
    if (!valid(id) || hidden > 1) return 0;
    return SDL_ShowCursor(hidden ? SDL_DISABLE : SDL_ENABLE) >= 0;
}
