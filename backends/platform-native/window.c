// One SDL event pump on the application main thread. Drain every live window.
#include <stdbool.h>
#if defined(_WIN32)
#define SDL_MAIN_HANDLED
#endif
#include <SDL2/SDL.h>
#include <SDL2/SDL_syswm.h>
#include "window.h"
#if defined(SDL_VIDEO_DRIVER_COCOA)
#include <SDL2/SDL_metal.h>
#endif
#include <string.h>

// Signed 1/256 steps. Clamp before conversion, round ties away from zero.
static int32_t wheel_units(double steps) {
    double v = steps * 256.0;
    if (v != v) return 0;
    if (v >= INT32_MAX) return INT32_MAX;
    if (v <= INT32_MIN) return INT32_MIN;
    return (int32_t)(v < 0 ? v - 0.5 : v + 0.5);
}

enum { MAX_WINDOWS = 16, QUEUE_SIZE = 512 };
typedef struct {
    uint64_t stamp, serial;
    int32_t words[5], position[4];
    char *text;
} Record;

typedef struct {
    SDL_Window *window;
#if defined(SDL_VIDEO_DRIVER_COCOA)
    SDL_MetalView metal;
#endif
    uint32_t id, sdl_id;
    int hidden, event_width, event_height;
    bool minimized, obscured, owns_fullscreen, cursor_requested;
    size_t head, count, peak;
    uint64_t stalls;
    Record queue[QUEUE_SIZE];
} Slot;

static Slot slots[MAX_WINDOWS];
static unsigned live;
static bool background;
static uint32_t next_id = 1, capture_owner, confine_owner, text_owner;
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

// The window as its system names it, for a graphics library that makes a surface
// of it. The kinds are 1 Cocoa, 2 Win32, 3 Xlib and 4 Wayland.
uint32_t bs_window_native(uint32_t id, uint64_t *words, size_t count) {
    Slot *s = lookup(id);
    SDL_SysWMinfo info;
    SDL_VERSION(&info.version);
    if (!s || !words || count != 3 || !SDL_GetWindowWMInfo(s->window, &info)) return 0;
    memset(words, 0, 3 * sizeof *words);
#if defined(SDL_VIDEO_DRIVER_COCOA)
    if (info.subsystem == SDL_SYSWM_COCOA) {
        if (!bs_window_metal_layer(id)) return 0;
        words[1] = (uintptr_t)s->metal;
        return 1;
    }
#endif
#if defined(SDL_VIDEO_DRIVER_WINDOWS)
    if (info.subsystem == SDL_SYSWM_WINDOWS) {
        words[0] = (uintptr_t)info.info.win.hinstance;
        words[1] = (uintptr_t)info.info.win.window;
        return words[0] && words[1] ? 2 : 0;
    }
#endif
#if defined(SDL_VIDEO_DRIVER_X11)
    if (info.subsystem == SDL_SYSWM_X11) {
        words[0] = (uintptr_t)info.info.x11.display;
        words[1] = info.info.x11.window;
        words[2] = (uint32_t)DefaultScreen(info.info.x11.display);
        return 3;
    }
#endif
#if defined(SDL_VIDEO_DRIVER_WAYLAND)
    if (info.subsystem == SDL_SYSWM_WAYLAND) {
        words[0] = (uintptr_t)info.info.wl.display;
        words[1] = (uintptr_t)info.info.wl.surface;
        return 4;
    }
#endif
    return 0;
}

static Slot *by_sdl(uint32_t id) {
    if (!id) return NULL;
    for (size_t i = 0; i < MAX_WINDOWS; ++i)
        if (slots[i].sdl_id == id) return &slots[i];
    return NULL;
}

static uint64_t last_ms, last_now;
static uint64_t sample_ms(void) {
    uint64_t now = SDL_GetTicks64();
    if (now > last_now) last_now = now;
    return last_now;
}
static int controllers;
static uint32_t cursor_owner;
static int cursor_previous, cursor_written;
static SDL_GameController *pads[8];

static uint32_t motor_owner[8];

static int stop_motor(size_t i) {
    if (!motor_owner[i]) return 1;
    if (SDL_GameControllerRumble(pads[i],0,0,0)<0) return -1;
    motor_owner[i] = 0;
    return 1;
}

static void stop_motors(uint32_t owner) {
    for (size_t i=0;i<8;++i) {
        if (!owner || owner==motor_owner[i]) stop_motor(i);
    }
}

static void remove_pad(SDL_JoystickID id) {
    for (size_t i = 0; i < 8; ++i) {
        if (!pads[i]) continue;
        SDL_Joystick *stick = SDL_GameControllerGetJoystick(pads[i]);
        if (SDL_JoystickInstanceID(stick) != id) continue;
        stop_motor(i);
        motor_owner[i] = 0;
        SDL_GameControllerClose(pads[i]);
        pads[i] = NULL;
        break;
    }
}

uint32_t bs_window_create(int32_t width, int32_t height, uint32_t flags) {
    if (live == MAX_WINDOWS || !next_id || width <= 0 || height <= 0 || flags > 3) return 0;
#if defined(_WIN32)
    // Blood supplies the process entry point, without SDL2main.
    if (!live) SDL_SetMainReady();
#endif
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
        last_ms = last_now = 0;
        controllers = SDL_InitSubSystem(SDL_INIT_GAMECONTROLLER) == 0;
    }
    Slot *s = slots;
    while (s->window) ++s;
    s->window = window;
    // Advance in FIFO order. SDL_GetWindowSize can already describe a later event.
    SDL_GetWindowSize(window, &s->event_width, &s->event_height);
    s->sdl_id = SDL_GetWindowID(window);
    s->id = next_id++;
    ++live;
    return s->id;
}

uint32_t bs_window_open(int32_t width, int32_t height) {
    return bs_window_create(width, height, 1);
}

// Reserve zero in the poll ABI for "no event". The high endpoint leaves
// room for the sentinel offset even when a synthetic clock saturates.
static uint64_t tick_ns(uint64_t ms) {
    if (ms>(UINT64_MAX-1)/1000000ULL) return UINT64_MAX-1;
    return ms*1000000ULL;
}

uint64_t bs_window_now_ns(void) {
    return tick_ns(sample_ms());
}

// Per-window pressure. A blocked poll leaves SDL input untouched.
uint32_t bs_window_pressure(uint32_t id, uint64_t *words, size_t count) {
    Slot *s = lookup(id);
    if (!s || !words || count != 5) return 0;
    words[0] = s->count;
    words[1] = QUEUE_SIZE;
    words[2] = s->peak;
    words[3] = s->stalls;
    words[4] = s->count ? s->queue[s->head].stamp-1 : 0;
    return 1;
}

// SDL2 event stamps wrap every 2^32 ms. Use the nearest past half-cycle.
// Future or ambiguous samples use arrival time, preserving queue order.
static uint64_t event_ms(uint64_t now, uint32_t raw, uint64_t previous) {
    uint32_t age = (uint32_t)now - raw;
    uint64_t stamp = age<=INT32_MAX && age<=now ? now-age : now;
    return stamp>previous ? stamp : previous;
}

static bool suspended(const Slot *s) {
    return background || s->minimized || s->obscured;
}

uint32_t bs_window_suspended(uint32_t id) {
    Slot *s = lookup(id);
    return !s || suspended(s);
}

static int cursor_hidden(const Slot *s) {
    if (s->cursor_requested) return s->hidden;
    int current = SDL_ShowCursor(SDL_QUERY);
    if (cursor_owner && current==cursor_written) current = cursor_previous;
    return current==SDL_DISABLE;
}

int32_t bs_window_pointer_state(uint32_t id) {
    Slot *s = lookup(id);
    if (!s) return -1;
    return (cursor_hidden(s) ? 1 : 0) | (capture_owner == id ? 2 : 0) |
        (confine_owner == id && SDL_GetWindowMouseGrab(s->window) ? 8 : 0);
}

static void unconfine(Slot *s) {
    SDL_SetWindowMouseGrab(s->window, SDL_FALSE);
    confine_owner = 0;
}

// Unlike relative capture this preserves absolute motion and cursor visibility.
// SDL has a single grab owner. Never take another window's grab implicitly.
int32_t bs_window_confine(uint32_t id, uint32_t enabled) {
    Slot *s = lookup(id);
    if (!s) return -4;
    if (enabled>1) return -1;
    if (confine_owner && confine_owner!=id) return -5;
    if (!enabled) {
        if (!confine_owner) return 1;
        unconfine(s);
        if (!SDL_GetWindowMouseGrab(s->window)) return 1;
        confine_owner = id;
        return -1;
    }
    if (capture_owner || SDL_GetRelativeMouseMode()) return -5;
    if (suspended(s) || SDL_GetKeyboardFocus()!=s->window) return -3;
    SDL_Window *other = SDL_GetGrabbedWindow();
    if (other && other!=s->window) return -5;
    const char *driver = SDL_GetCurrentVideoDriver();
    if (!driver || !strcmp(driver,"dummy") || !strcmp(driver,"offscreen")) return -2;
    SDL_SetWindowMouseGrab(s->window,SDL_TRUE);
    if (!SDL_GetWindowMouseGrab(s->window)) {
        unconfine(s);
        return -1;
    }
    confine_owner = id;
    return 1;
}

uint32_t bs_window_capture(uint32_t id, uint32_t enabled) {
    SDL_Window *window = bs_window_borrow(id);
    if (!window || enabled > 1 || confine_owner || (capture_owner && capture_owner != id)) return 0;
    if (!capture_owner && SDL_GetRelativeMouseMode()) return 0;
    if (enabled && (bs_window_suspended(id) || SDL_GetKeyboardFocus() != window)) return 0;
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

// Borrow the event pump's existing controller handles. Snapshot once and
// never expose a partial list or OS pointers to the application.
int32_t bs_window_controllers(uint32_t id, uint32_t *ids, size_t capacity) {
    if (!lookup(id)) return -4;
    if (!controllers) return -2;
    if (capacity && !ids) return -1;
    uint32_t found[8];
    size_t count = 0;
    for (size_t i = 0; i < 8; ++i) {
        if (!pads[i] || !SDL_GameControllerGetAttached(pads[i])) continue;
        SDL_JoystickID instance = SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(pads[i]));
        if (instance >= 0) found[count++] = (uint32_t)instance;
    }
    if (capacity >= count && count) memcpy(ids, found, count * sizeof *ids);
    return (int32_t)count;
}

// 0 probes, 1 submits, 2 stops. Only a focused owner can start a pulse.
int32_t bs_window_rumble(uint32_t id, uint32_t device, uint32_t op,
                         uint32_t strong, uint32_t weak, uint32_t ms) {
    Slot *s = lookup(id);
    if (!s) return -4;
    if (op>2 || (op!=1 && (strong || weak || ms)) ||
        (op==1 && (strong>65535 || weak>65535 || !(strong || weak) || !ms || ms>5000)))
        return -6;
    if (!controllers) return -2;
    for (size_t i=0;i<8;++i) {
        SDL_GameController *pad = pads[i];
        if (!pad || !SDL_GameControllerGetAttached(pad) ||
            (uint32_t)SDL_JoystickInstanceID(SDL_GameControllerGetJoystick(pad))!=device) continue;
        if (!SDL_GameControllerHasRumble(pad)) return -2;
        if (!op) return 1;
        if (op==2) return motor_owner[i] && motor_owner[i]!=id ? -3 : stop_motor(i);
        if (suspended(s) || SDL_GetKeyboardFocus()!=s->window) return -3;
        if (SDL_GameControllerRumble(pad,(Uint16)strong,(Uint16)weak,ms)<0) return -1;
        motor_owner[i] = id;
        return 1;
    }
    return -5;
}

// SDL gives no acknowledgement of candidate placement. Success only means
// we submitted a logical rectangle for the current focused text owner.
uint32_t bs_window_text_region(uint32_t id, int32_t x, int32_t y, int32_t w, int32_t h) {
    Slot *s = lookup(id);
    if (!s || text_owner != id || suspended(s) || SDL_GetKeyboardFocus() != s->window ||
        !SDL_IsTextInputActive() || x < 0 || y < 0 || w <= 0 || h <= 0) return 0;
    int width, height;
    SDL_GetWindowSize(s->window, &width, &height);
    if (x >= width || y >= height || w > width - x || h > height - y) return 0;
    SDL_Rect rect = {x, y, w, h};
    SDL_SetTextInputRect(&rect);
    return 1;
}

// SDL text input is process-wide. Only the focused window may opt in.
uint32_t bs_window_text(uint32_t id, uint32_t enable) {
    Slot *s = lookup(id);
    if (!s || enable > 1 || (text_owner && text_owner != id)) return 0;
    if (enable) {
        if (suspended(s) || SDL_GetKeyboardFocus() != s->window) return 0;
        SDL_StartTextInput();
        if (!SDL_IsTextInputActive()) return 0;
        text_owner = id;
    } else if (text_owner == id) {
        SDL_Rect reset = {0};
        SDL_SetTextInputRect(&reset);
        SDL_StopTextInput();
        text_owner = 0;
    }
    return 1;
}

// SDL cursor visibility is process-wide. Save the value at each acquisition,
// and never restore over a different value written by an external caller.
static int release_cursor(uint32_t id) {
    if (!cursor_owner || cursor_owner!=id) return 1;
    cursor_owner = 0;
    int current = SDL_ShowCursor(SDL_QUERY);
    if (current<0) return 0;
    return current!=cursor_written || current==cursor_previous ||
           SDL_ShowCursor(cursor_previous)>=0;
}

static int apply_cursor(Slot *s) {
    if (suspended(s) || SDL_GetKeyboardFocus()!=s->window) return 1;
    if (cursor_owner!=s->id && !release_cursor(cursor_owner)) return 0;
    if (!s->cursor_requested) return 1;
    int current = SDL_ShowCursor(SDL_QUERY);
    if (current<0) return 0;
    int next = s->hidden ? SDL_DISABLE : SDL_ENABLE;
    if (current!=next && SDL_ShowCursor(next)<0) return 0;
    if (!cursor_owner || current!=cursor_written) cursor_previous = current;
    cursor_written = next;
    cursor_owner = s->id;
    return 1;
}

// Even a failed driver unlock must not strand ownership on a closed window.
static void release_input(uint32_t id) {
    stop_motors(id);
    release_cursor(id);
    if (confine_owner == id) unconfine(lookup(id));
    if (text_owner == id) bs_window_text(id, 0);
    if (capture_owner == id) {
        SDL_SetRelativeMouseMode(SDL_FALSE);
        capture_owner = 0;
    }
}

void bs_window_close(uint32_t id) {
    Slot *s = lookup(id);
    if (!s) return;
    release_input(id);
    for (size_t i = 0; i < s->count; ++i)
        SDL_free(s->queue[(s->head + i) % QUEUE_SIZE].text);
#if defined(SDL_VIDEO_DRIVER_COCOA)
    if (s->metal) SDL_Metal_DestroyView(s->metal);
#endif
    SDL_DestroyWindow(s->window);
    memset(s, 0, sizeof *s);
    if (--live) return;
    background = false;
    release_cursor(cursor_owner);
    for (size_t i = 0; i < 8; ++i) {
        motor_owner[i] = 0;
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

// SDL touch coordinates include both endpoints. Preserve outside hits as
// sentinels rather than wrapping a drag back onto an edge pixel.
static int32_t touch_coordinate(float value, int extent) {
    if (extent <= 0 || !(value >= 0)) return -1;
    if (value > 1) return extent;
    if (value == 1) return extent - 1;
    return (int32_t)((double)value * extent);
}

// Keep the SDL queue intact under backpressure. poll_any drains the oldest record.
static int pump(void) {
    for (size_t i = 0; i < MAX_WINDOWS; ++i)
        if (slots[i].count == QUEUE_SIZE) {
            if (slots[i].stalls != UINT64_MAX) ++slots[i].stalls;
            return 0;
        }
    SDL_Event e;
    while (SDL_PollEvent(&e)) {
        Slot *target = NULL;
        bool broadcast = false;
        int32_t kind, a = 0, b = 0;
        uint64_t device = 0;
        char *text = NULL;
        switch (e.type) {
        case SDL_DROPFILE:
        case SDL_DROPTEXT:
            SDL_free(e.drop.file);
            continue;
        case SDL_TEXTINPUT:
        case SDL_TEXTEDITING:
            target = by_sdl(e.type == SDL_TEXTINPUT ? e.text.windowID : e.edit.windowID);
            if (!target || text_owner != target->id) continue;
            if (e.type == SDL_TEXTINPUT) {
                kind = 20;
                text = SDL_strdup(e.text.text);
            } else {
                kind = 21;
                text = SDL_strdup(e.edit.text);
                a = e.edit.start;
                b = e.edit.length;
            }
            if (!text) kind = 22;
            break;
#if SDL_VERSION_ATLEAST(2, 0, 22)
        case SDL_TEXTEDITING_EXT:
            target = by_sdl(e.editExt.windowID);
            if (!target || text_owner != target->id) {
                SDL_free(e.editExt.text);
                continue;
            }
            text = e.editExt.text;
            kind = text ? 21 : 22;
            a = e.editExt.start;
            b = e.editExt.length;
            break;
#endif
        case SDL_APP_TERMINATING:
        case SDL_QUIT:
            stop_motors(0);
            release_cursor(cursor_owner);
            if (confine_owner) unconfine(lookup(confine_owner));
            if (text_owner) release_input(text_owner);
            if (capture_owner) release_input(capture_owner);
            broadcast = true;
            kind = 7;
            break;
        case SDL_APP_WILLENTERBACKGROUND:
        case SDL_APP_DIDENTERBACKGROUND:
            if (background) continue;
            background = true;
            stop_motors(0);
            release_cursor(cursor_owner);
            if (confine_owner) unconfine(lookup(confine_owner));
            if (text_owner) release_input(text_owner);
            if (capture_owner) release_input(capture_owner);
            broadcast = true;
            kind = 4;
            break;
        case SDL_APP_DIDENTERFOREGROUND: {
            if (!background) continue;
            background = false;
            SDL_Window *focused = SDL_GetKeyboardFocus();
            target = focused ? by_sdl(SDL_GetWindowID(focused)) : NULL;
            if (!target || suspended(target)) continue;
            apply_cursor(target);
            kind = 5;
            break;
        }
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
        case SDL_MOUSEWHEEL: {
            target = by_sdl(e.wheel.windowID);
            if (!target || e.wheel.which == SDL_TOUCH_MOUSEID) continue;
            double sign = e.wheel.direction == SDL_MOUSEWHEEL_FLIPPED ? -1.0 : 1.0;
            // SDL 2.0.18+ provides fractional steps. Also accept integer-only injected events.
            double x = e.wheel.preciseX ? e.wheel.preciseX : e.wheel.x;
            double y = e.wheel.preciseY ? e.wheel.preciseY : e.wheel.y;
            a = wheel_units(x * sign);
            b = wheel_units(-y * sign);
            kind = 27;
            break;
        }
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
            int w = target->event_width, h = target->event_height;
            kind = e.type == SDL_FINGERDOWN ? 11 : e.type == SDL_FINGERMOTION ? 12 : 13;
            a = touch_coordinate(e.tfinger.x, w);
            b = touch_coordinate(e.tfinger.y, h);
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
            case SDL_WINDOWEVENT_HIDDEN:
            case SDL_WINDOWEVENT_MINIMIZED: {
                bool paused = suspended(target);
                if (e.window.event == SDL_WINDOWEVENT_HIDDEN) target->obscured = true;
                else target->minimized = true;
                if (paused) continue;
                release_input(target->id);
                kind = 4;
                break;
            }
            case SDL_WINDOWEVENT_SHOWN:
            case SDL_WINDOWEVENT_RESTORED:
            case SDL_WINDOWEVENT_MAXIMIZED: {
                bool paused = suspended(target);
                if (e.window.event == SDL_WINDOWEVENT_SHOWN) target->obscured = false;
                else target->minimized = false;
                if (!paused || suspended(target)) continue;
                if (SDL_GetKeyboardFocus() == target->window) {
                    apply_cursor(target);
                    kind = 5;
                } else {
                    kind = 6;
                    SDL_GetWindowSize(target->window, &a, &b);
                }
                break;
            }
            case SDL_WINDOWEVENT_FOCUS_LOST:
                if (suspended(target)) continue;
                release_input(target->id);
                kind = 4;
                break;
            case SDL_WINDOWEVENT_FOCUS_GAINED:
                if (suspended(target)) continue;
                apply_cursor(target);
                kind = 5;
                break;
            case SDL_WINDOWEVENT_SIZE_CHANGED:
                target->event_width = e.window.data1;
                target->event_height = e.window.data2;
                kind = 6;
                a = e.window.data1;
                b = e.window.data2;
                break;
            case SDL_WINDOWEVENT_CLOSE: release_input(target->id); kind = 7; break;
            default: continue;
            }
            break;
        default: continue;
        }
        if (kind == 17 || kind == 18) broadcast = true;
        if (kind >= 14 && kind <= 16) {
            SDL_Window *focused = SDL_GetKeyboardFocus();
            if (focused) target = by_sdl(SDL_GetWindowID(focused));
            else if (live == 1) {
                for (size_t i = 0; i < MAX_WINDOWS; ++i)
                    if (slots[i].window) target = &slots[i];
            }
        }
        if (!target && !broadcast) continue;
        if (target && suspended(target) && (kind <= 3 || (kind >= 8 && kind <= 16) || kind == 27)) continue;
        Record record = {0};
        record.text = text;
        bool button = kind == 9 || kind == 10;
        if (target && (kind == 3 || (kind >= 11 && kind <= 13) ||
                       (button && capture_owner != target->id))) {
            record.position[0] = button ? e.button.x : a;
            record.position[1] = button ? e.button.y : b;
            record.position[2] = target->event_width;
            record.position[3] = target->event_height;
        }
        int32_t *words = record.words;
        words[0] = kind;
        words[1] = a;
        words[2] = b;
        words[3] = (int32_t)device;
        words[4] = (int32_t)(device >> 32);
        last_ms = event_ms(sample_ms(), e.common.timestamp, last_ms);
        record.stamp = tick_ns(last_ms) + 1;
        for (size_t i = 0; i < MAX_WINDOWS; ++i) {
            Slot *s = &slots[i];
            if (!s->window || (!broadcast && s != target)) continue;
            record.serial = ++serial;
            s->queue[(s->head + s->count) % QUEUE_SIZE] = record;
            ++s->count;
            if (s->count > s->peak) s->peak = s->count;
        }
        return 1;
    }
    return 0;
}

static uint64_t pop(Slot *s, int32_t *words) {
    const Record *record = &s->queue[s->head];
    memcpy(words, record->words, sizeof record->words);
    if (record->text) SDL_free(record->text);
    s->head = (s->head + 1) % QUEUE_SIZE;
    --s->count;
    return record->stamp;
}

uint32_t bs_window_discard_text(uint32_t id) {
    Slot *s = lookup(id);
    if (!s || !s->count || !s->queue[s->head].text) return 0;
    int32_t words[5];
    pop(s, words);
    return 1;
}

uint64_t bs_window_poll(uint32_t id, int32_t *words, size_t count) {
    Slot *s = lookup(id);
    if (!s || !words || count < 5) return 0;
    for (;;) {
        while (!s->count && pump()) {}
        if (!s->count) return 0;
        uint64_t stamp = pop(s, words);
        if (words[0] < 20 || words[0] >= 24) return stamp;
    }
}

static uint64_t next_event(int32_t *words, uint8_t *bytes, size_t capacity, bool include_text, int32_t *position) {
    for (;;) {
        Slot *first = NULL;
        for (size_t i = 0; i < MAX_WINDOWS; ++i) {
            Slot *s = &slots[i];
            if (s->count && (!first || s->queue[s->head].serial < first->queue[first->head].serial))
                first = s;
        }
        if (first) {
            words[5] = (int32_t)first->id;
            const Record *r = &first->queue[first->head];
            if (position) memcpy(position, r->position, sizeof r->position);
            if (include_text && r->text) {
                size_t n = strlen(r->text);
                if (n > INT32_MAX) {
                    uint64_t stamp = pop(first, words);
                    words[0] = 22;
                    return stamp;
                }
                words[6] = (int32_t)n;
                if (n > capacity) {
                    words[0] = 23; // required length, retry without consuming
                    return r->stamp;
                }
                if (n) memcpy(bytes, r->text, n);
            }
            uint64_t stamp = pop(first, words);
            if (include_text || words[0] < 20 || words[0] >= 24) return stamp;
            continue;
        }
        if (!pump()) return 0;
    }
}

uint64_t bs_window_poll_any(int32_t *words, size_t count) {
    if (!live || !words || count < 6) return 0;
    return next_event(words, NULL, 0, false, NULL);
}

uint64_t bs_window_poll_entry(int32_t *words, size_t count, uint8_t *bytes, size_t capacity) {
    if (!live || !words || count < 7 || (!bytes && capacity)) return 0;
    words[6] = 0;
    return next_event(words, bytes, capacity, true, NULL);
}

uint64_t bs_window_poll_located(int32_t *words, size_t count, uint8_t *bytes, size_t capacity, uint32_t include_text) {
    if (!live || !words || count != 11 || (!bytes && capacity) || include_text > 1) return 0;
    words[6] = 0;
    return next_event(words, bytes, capacity, include_text != 0, words + 7);
}

uint32_t bs_window_metrics(uint32_t id, int32_t *words, size_t count) {
    SDL_Window *window = bs_window_borrow(id);
    if (!window || !words || count != 12) return 0;
    int index = SDL_GetWindowDisplayIndex(window);
    int displays = SDL_GetNumVideoDisplays();
    SDL_DisplayMode mode = {0};
    // Display hotplug can invalidate the index between calls. Window dimensions
    // still belong to the live window and must remain available for rendering.
    if (index < 0 || index >= displays || SDL_GetCurrentDisplayMode(index, &mode)) {
        index = -1;
        displays = 0;
        mode = (SDL_DisplayMode){0};
    }
    uint32_t flags = SDL_GetWindowFlags(window);
    if (!(flags & SDL_WINDOW_FULLSCREEN)) lookup(id)->owns_fullscreen = false;
    int w, h, pw, ph;
    SDL_GetWindowSize(window, &w, &h);
#if SDL_VERSION_ATLEAST(2, 26, 0)
    SDL_GetWindowSizeInPixels(window, &pw, &ph);
#else
    // Earlier SDL cannot query the framebuffer of a generic window.
    pw = ph = 0;
#endif
    bool paused = bs_window_suspended(id) || (flags & SDL_WINDOW_MINIMIZED);
    if (paused) pw = ph = 0;
    const int32_t snapshot[] = {
        index, displays, mode.w, mode.h, mode.refresh_rate, w, h, pw, ph,
        !paused && !!(flags & SDL_WINDOW_INPUT_FOCUS), !!(flags & SDL_WINDOW_FULLSCREEN),
        capture_owner == id || cursor_hidden(lookup(id))
    };
    memcpy(words, snapshot, sizeof snapshot);
    return 1;
}

// SDL can report success for two desktop fullscreen windows on one output
// while leaving one at its old size. Query current display indices on each call.
int32_t bs_window_request_fullscreen(uint32_t id, uint32_t enabled) {
    Slot *s = lookup(id);
    if (!s) return -4;
    if (enabled>1) return -1;
    const bool active = (SDL_GetWindowFlags(s->window) & SDL_WINDOW_FULLSCREEN)!=0;
    if (!active) s->owns_fullscreen = false;
    if (active && !s->owns_fullscreen) return -5;
    if (active==enabled) return 1;
    if (enabled) {
        int output = SDL_GetWindowDisplayIndex(s->window);
        if (output<0) return 0;
        for (size_t i=0;i<MAX_WINDOWS;++i) {
            SDL_Window *other = slots[i].window;
            if (!other || other==s->window || !(SDL_GetWindowFlags(other)&SDL_WINDOW_FULLSCREEN)) continue;
            int index = SDL_GetWindowDisplayIndex(other);
            if (index<0) return -1;
            if (index==output) return -5;
        }
    }
    if (SDL_SetWindowFullscreen(s->window,enabled ? SDL_WINDOW_FULLSCREEN_DESKTOP : 0)) return -1;
    s->owns_fullscreen = enabled!=0;
    return 1;
}

uint32_t bs_window_fullscreen(uint32_t id, uint32_t enabled) {
    return bs_window_request_fullscreen(id,enabled)==1;
}

uint32_t bs_window_hide_cursor(uint32_t id, uint32_t hidden) {
    Slot *s = lookup(id);
    if (!s || hidden > 1) return 0;
    int old = s->hidden;
    bool requested = s->cursor_requested;
    s->hidden = hidden;
    s->cursor_requested = true;
    if (apply_cursor(s)) return 1;
    s->hidden = old;
    s->cursor_requested = requested;
    return 0;
}

uint32_t bs_window_restore_cursor(uint32_t id) {
    Slot *s = lookup(id);
    if (!s) return 0;
    s->cursor_requested = false;
    return release_cursor(id);
}

// Query a fresh snapshot. Display indices may change between calls.
int32_t bs_window_monitor(uint32_t id, int32_t index, int32_t *words, size_t count) {
    SDL_Window *window = bs_window_borrow(id);
    if (!window || !words || count != 7) return -1;
    int displays = SDL_GetNumVideoDisplays();
    if (displays < 0) return -1;
    if (index < -1 || (index >= 0 && index >= displays)) return -2;
    if (!displays) return 0;
    if (index == -1) index = SDL_GetWindowDisplayIndex(window);
    SDL_DisplayMode mode;
    if (index < 0 || index >= displays || SDL_GetCurrentDisplayMode(index, &mode)) return -1;
    SDL_Rect usable;
    if (SDL_GetDisplayUsableBounds(index, &usable)) usable = (SDL_Rect){0};
    int32_t snapshot[7] = {index, displays, mode.w, mode.h, mode.refresh_rate, usable.w, usable.h};
    memcpy(words, snapshot, sizeof snapshot);
    return 1;
}

static int clipboard_access(uint32_t id) {
    Slot *slot = lookup(id);
    if (!slot) return -5;
    if (suspended(slot) || SDL_GetKeyboardFocus() != slot->window) return -4;
    return 0;
}

int64_t bs_window_clip_read(uint32_t id, uint8_t *dst, size_t capacity) {
    int access = clipboard_access(id);
    if (access) return access;
    if (!dst && capacity) return -2;
    SDL_ClearError();
    char *text = SDL_GetClipboardText();
    if (!text) return -1;
    size_t n = 0;
    while (n <= 65536 && text[n]) ++n;
    int64_t result;
    if (!n && *SDL_GetError()) result = -1;
    else if (n > 65536) result = -9;
    else if (n > capacity) result = -16 - (int64_t)n;
    else {
        if (n) memcpy(dst, text, n);
        result = (int64_t)n;
    }
    SDL_free(text);
    return result;
}

int64_t bs_window_clip_write(uint32_t id, const uint8_t *bytes, size_t len) {
    int access = clipboard_access(id);
    if (access) return access;
    if (len > 65536) return -9;
    if (len && (!bytes || memchr(bytes, 0, len))) return -2;
    char *text = SDL_malloc(len + 1);
    if (!text) return -1;
    if (len) memcpy(text, bytes, len);
    text[len] = 0;
    int status = SDL_SetClipboardText(text);
    SDL_free(text);
    return status == 0 ? (int64_t)len : -1;
}
