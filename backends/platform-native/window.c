// Single owned SDL window. All calls run on the application main thread.
#include <SDL2/SDL.h>
#include <stdint.h>
#include <string.h>

static SDL_Window *window;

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
    return SDL_GetWindowID(window);
}

uint64_t bs_window_now_ns(void) { return SDL_GetTicks64() * 1000000ULL; }

void bs_window_close(uint32_t id) {
    if (!valid(id)) return;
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

// words = kind, a, b. Return 0 for empty and timestamp + 1 otherwise.
// Lift SDL's wrapping millisecond timestamps into the current 64-bit epoch.
uint64_t bs_window_poll(uint32_t id, int32_t *words, size_t count) {
    if (!valid(id) || count < 3) return 0;
    SDL_Event e;
    while (SDL_PollEvent(&e)) {
        int32_t kind, a = 0, b = 0;
        switch (e.type) {
        case SDL_QUIT: kind = 7; break;
        case SDL_KEYDOWN:
        case SDL_KEYUP:
            if (e.key.windowID != id) continue;
            kind = e.type == SDL_KEYDOWN ? 1 : 2;
            a = e.key.keysym.scancode;
            break;
        case SDL_MOUSEMOTION:
            if (e.motion.windowID != id) continue;
            kind = 3;
            a = e.motion.x;
            b = e.motion.y;
            break;
        case SDL_WINDOWEVENT:
            if (e.window.windowID != id) continue;
            switch (e.window.event) {
            case SDL_WINDOWEVENT_FOCUS_LOST: kind = 4; break;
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
        uint64_t now = SDL_GetTicks64();
        uint32_t age = (uint32_t)now - e.common.timestamp;
        return (now - age) * 1000000ULL + 1;
    }
    return 0;
}
