// One SDL event pump on the application main thread. Drain every live window.
#include <stdbool.h>
#include <SDL2/SDL.h>
#include "window.h"
#if defined(SDL_VIDEO_DRIVER_COCOA)
#include <SDL2/SDL_metal.h>
#endif
#include <string.h>

enum { MAX_WINDOWS = 16, QUEUE_SIZE = 512 };
typedef struct {
    uint64_t stamp, serial;
    int32_t words[5];
} Record;

typedef struct {
    SDL_Window *window;
#if defined(SDL_VIDEO_DRIVER_COCOA)
    SDL_MetalView metal;
#endif
    uint32_t id, sdl_id;
    int hidden;
    size_t head, count;
    Record queue[QUEUE_SIZE];
} Slot;

static Slot slots[MAX_WINDOWS];
static unsigned live;
static uint32_t next_id = 1, capture_owner;
static uint64_t serial;

static Slot *lookup(uint32_t id) {
    if (!id) return NULL;
    for (size_t i = 0; i < MAX_WINDOWS; ++i)
        if (slots[i].id == id) return &slots[i];
    return NULL;
}

SDL_Window *bs_window_borrow(uint32_t id) {
    Slot *s = lookup(id);
    return s ? s->window : NULL;
}

// wgpu owns the device. SDL owns one view per live window and lends its layer.
#if defined(SDL_VIDEO_DRIVER_COCOA)
void *bs_window_metal_layer(uint32_t id) {
    Slot *s = lookup(id);
    if (!s) return NULL;
    if (!s->metal) s->metal = SDL_Metal_CreateView(s->window);
    if (!s->metal) return NULL;
    void *layer = SDL_Metal_GetLayer(s->metal);
    if (!layer) {
        SDL_Metal_DestroyView(s->metal);
        s->metal = NULL;
    }
    return layer;
}
#endif

static Slot *by_sdl(uint32_t id) {
    if (!id) return NULL;
    for (size_t i = 0; i < MAX_WINDOWS; ++i)
        if (slots[i].sdl_id == id) return &slots[i];
    return NULL;
}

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

uint32_t bs_window_create(int32_t width, int32_t height, uint32_t flags) {
    if (live == MAX_WINDOWS || !next_id || width <= 0 || height <= 0 || flags > 3) return 0;
    if (!live && SDL_InitSubSystem(SDL_INIT_VIDEO)) return 0;
    uint32_t options = (flags & 1 ? SDL_WINDOW_RESIZABLE : 0) |
                       (flags & 2 ? SDL_WINDOW_ALLOW_HIGHDPI : 0);
    SDL_Window *window = SDL_CreateWindow("Bloodsport", SDL_WINDOWPOS_CENTERED,
                                           SDL_WINDOWPOS_CENTERED, width, height, options);
    if (!window) {
        if (!live) SDL_QuitSubSystem(SDL_INIT_VIDEO);
        return 0;
    }
    if (!live) {
        last_ms = 0;
        initial_cursor = SDL_ShowCursor(SDL_QUERY);
        controllers = SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER) == 0;
    }
    Slot *s = slots;
    while (s->window) ++s;
    s->window = window;
    s->sdl_id = SDL_GetWindowID(window);
    s->id = next_id++;
    s->hidden = initial_cursor == SDL_DISABLE;
    ++live;
    return s->id;
}

uint32_t bs_window_open(int32_t width, int32_t height) {
    return bs_window_create(width, height, 1);
}

uint64_t bs_window_now_ns(void) { return SDL_GetTicks64() * 1000000ULL; }

uint32_t bs_window_capture(uint32_t id, uint32_t enabled) {
    SDL_Window *window = bs_window_borrow(id);
    if (!window || enabled > 1 || (capture_owner && capture_owner != id)) return 0;
    if (enabled && SDL_GetKeyboardFocus() != window) return 0;
    if (SDL_SetRelativeMouseMode(enabled ? SDL_TRUE : SDL_FALSE)) return 0;
    capture_owner = enabled ? id : 0;
    return 1;
}

uint32_t bs_window_devices(uint32_t id) {
    SDL_Window *window = bs_window_borrow(id);
    if (!window) return 0;
    return (controllers ? 1u : 0u) | (SDL_GetNumTouchDevices() > 0 ? 2u : 0u) |
           (SDL_GetWindowDisplayIndex(window) >= 0 ? 4u : 0u) |
           (SDL_ShowCursor(SDL_QUERY) >= 0 ? 8u : 0u);
}

void bs_window_close(uint32_t id) {
    Slot *s = lookup(id);
    if (!s) return;
    if (capture_owner == id) bs_window_capture(id, 0);
#if defined(SDL_VIDEO_DRIVER_COCOA)
    if (s->metal) SDL_Metal_DestroyView(s->metal);
#endif
    SDL_DestroyWindow(s->window);
    memset(s, 0, sizeof *s);
    if (--live) return;
    if (initial_cursor >= 0) SDL_ShowCursor(initial_cursor);
    SDL_SetRelativeMouseMode(SDL_FALSE);
    for (size_t i = 0; i < 8; ++i) {
        if (pads[i]) SDL_GameControllerClose(pads[i]);
        pads[i] = NULL;
    }
    if (controllers) SDL_QuitSubSystem(SDL_INIT_GAMECONTROLLER);
    capture_owner = 0;
    SDL_QuitSubSystem(SDL_INIT_VIDEO);
}

uint32_t bs_window_title(uint32_t id, const uint8_t *bytes, size_t n) {
    char title[256];
    SDL_Window *window = bs_window_borrow(id);
    if (!window || (n && !bytes) || n >= sizeof title || (n && memchr(bytes, 0, n))) return 0;
    if (n) memcpy(title, bytes, n);
    title[n] = 0;
    SDL_SetWindowTitle(window, title);
    return 1;
}

// Keep the SDL queue intact under backpressure. poll_any drains the oldest record.
static int pump(void) {
    for (size_t i = 0; i < MAX_WINDOWS; ++i)
        if (slots[i].count == QUEUE_SIZE) return 0;
    SDL_Event e;
    while (SDL_PollEvent(&e)) {
        Slot *target = NULL;
        bool broadcast = false;
        int32_t kind, a = 0, b = 0;
        uint64_t device = 0;
        switch (e.type) {
        case SDL_QUIT: broadcast = true; kind = 7; break;
        case SDL_KEYDOWN:
        case SDL_KEYUP:
            target = by_sdl(e.key.windowID);
            if (!target) continue;
            kind = e.type == SDL_KEYDOWN ? 1 : 2;
            a = e.key.keysym.scancode;
            break;
        case SDL_MOUSEMOTION:
            target = by_sdl(e.motion.windowID);
            if (!target || e.motion.which == SDL_TOUCH_MOUSEID) continue;
            if (capture_owner == target->id) {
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
            target = by_sdl(e.button.windowID);
            if (!target || e.button.which == SDL_TOUCH_MOUSEID) continue;
            kind = e.type == SDL_MOUSEBUTTONDOWN ? 9 : 10;
            a = e.button.button;
            break;
        case SDL_FINGERDOWN:
        case SDL_FINGERMOTION:
        case SDL_FINGERUP: {
            target = by_sdl(e.tfinger.windowID);
            if (!target || e.tfinger.touchId == SDL_MOUSE_TOUCHID) continue;
            int w, h;
            SDL_GetWindowSize(target->window, &w, &h);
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
            target = by_sdl(e.window.windowID);
            if (!target) continue;
            switch (e.window.event) {
            case SDL_WINDOWEVENT_FOCUS_LOST:
                if (capture_owner == target->id) bs_window_capture(target->id, 0);
                if (!SDL_GetKeyboardFocus()) SDL_ShowCursor(initial_cursor);
                kind = 4;
                break;
            case SDL_WINDOWEVENT_FOCUS_GAINED:
                SDL_ShowCursor(target->hidden ? SDL_DISABLE : SDL_ENABLE);
                kind = 5;
                break;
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
        if (kind == 17 || kind == 18) broadcast = true;
        if (kind >= 14 && kind <= 16) {
            SDL_Window *focused = SDL_GetKeyboardFocus();
            if (focused) target = by_sdl(SDL_GetWindowID(focused));
            else if (live == 1) broadcast = true;
        }
        if (!target && !broadcast) continue;
        Record record = {0};
        int32_t *words = record.words;
        words[0] = kind;
        words[1] = a;
        words[2] = b;
        words[3] = (int32_t)device;
        words[4] = (int32_t)(device >> 32);
        uint64_t now = SDL_GetTicks64();
        uint32_t age = (uint32_t)now - e.common.timestamp;
        uint64_t stamp = age <= now ? now - age : now;
        if (stamp > last_ms) last_ms = stamp;
        record.stamp = last_ms * 1000000ULL + 1;
        for (size_t i = 0; i < MAX_WINDOWS; ++i) {
            Slot *s = &slots[i];
            if (!s->window || (!broadcast && s != target)) continue;
            record.serial = ++serial;
            s->queue[(s->head + s->count) % QUEUE_SIZE] = record;
            ++s->count;
        }
        return 1;
    }
    return 0;
}

static uint64_t pop(Slot *s, int32_t *words) {
    const Record *record = &s->queue[s->head];
    memcpy(words, record->words, sizeof record->words);
    s->head = (s->head + 1) % QUEUE_SIZE;
    --s->count;
    return record->stamp;
}

uint64_t bs_window_poll(uint32_t id, int32_t *words, size_t count) {
    Slot *s = lookup(id);
    if (!s || !words || count < 5) return 0;
    while (!s->count && pump()) {}
    return s->count ? pop(s, words) : 0;
}

uint64_t bs_window_poll_any(int32_t *words, size_t count) {
    if (!live || !words || count < 6) return 0;
    for (;;) {
        Slot *first = NULL;
        for (size_t i = 0; i < MAX_WINDOWS; ++i) {
            Slot *s = &slots[i];
            if (s->count && (!first || s->queue[s->head].serial < first->queue[first->head].serial))
                first = s;
        }
        if (first) {
            words[5] = (int32_t)first->id;
            return pop(first, words);
        }
        if (!pump()) return 0;
    }
}

uint32_t bs_window_metrics(uint32_t id, int32_t *words, size_t count) {
    SDL_Window *window = bs_window_borrow(id);
    if (!window || !words || count != 12) return 0;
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
        capture_owner == id || lookup(id)->hidden
    };
    memcpy(words, snapshot, sizeof snapshot);
    return 1;
}

uint32_t bs_window_fullscreen(uint32_t id, uint32_t enabled) {
    SDL_Window *window = bs_window_borrow(id);
    if (!window || enabled > 1) return 0;
    return SDL_SetWindowFullscreen(window, enabled ? SDL_WINDOW_FULLSCREEN_DESKTOP : 0) == 0;
}

uint32_t bs_window_hide_cursor(uint32_t id, uint32_t hidden) {
    Slot *s = lookup(id);
    if (!s || hidden > 1) return 0;
    if ((live == 1 || SDL_GetKeyboardFocus() == s->window) &&
        SDL_ShowCursor(hidden ? SDL_DISABLE : SDL_ENABLE) < 0) return 0;
    s->hidden = hidden;
    return 1;
}
