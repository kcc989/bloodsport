// SDL dummy has no focus or hardware pointer lock. Use the real SDL queue with
// deterministic focus and an injected driver failure when unlocking.
#include <assert.h>
#include <SDL2/SDL.h>
static SDL_Window *focused;
static int fail_unlock;
static SDL_Window *focus(void) { return focused; }
static int relative(SDL_bool enabled) { return !enabled && fail_unlock ? -1 : 0; }
#define SDL_GetKeyboardFocus focus
#define SDL_SetRelativeMouseMode relative
#include "../../../backends/platform-native/window.c"

static void app(Uint32 type) {
    SDL_Event event = {.type = type};
    assert(SDL_PushEvent(&event) == 1);
}

static void window(uint32_t id, Uint8 action) {
    SDL_Event e = {.type = SDL_WINDOWEVENT};
    e.window.windowID = SDL_GetWindowID(bs_window_borrow(id));
    e.window.event = action;
    assert(SDL_PushEvent(&e) == 1);
}

static void expect(uint32_t id, int kind) {
    int32_t words[6];
    assert(bs_window_poll_any(words, 6));
    assert(words[0] == kind && (uint32_t)words[5] == id);
}

static void empty(void) {
    int32_t words[6];
    assert(!bs_window_poll_any(words, 6));
}

int main(void) {
    const uint64_t wrap = UINT64_C(1)<<32;
    assert(event_ms(wrap+4, UINT32_MAX, 0)==wrap-1);
    assert(event_ms(wrap+4, 5, 0)==wrap+4);
    assert(event_ms(wrap+4, 1, wrap+3)==wrap+3);
    assert(event_ms(2, UINT32_MAX, 0)==2);
    assert(event_ms(wrap, UINT32_C(0x80000000), 0)==wrap);
    assert(tick_ns(UINT64_MAX)+1==UINT64_MAX);
    assert(tick_ns(5)==5000000);
    for (int round = 0; round < 3; ++round) {
        uint32_t a = bs_window_open(100, 100), b = bs_window_open(200, 200);
        int32_t words[12];
        assert(a && b);
        while (bs_window_poll_any(words, 6)) {}
        focused = bs_window_borrow(a);
        assert(!bs_window_suspended(a) && bs_window_capture(a, 1));
        assert(bs_window_text(a, 1));
        app(SDL_APP_WILLENTERBACKGROUND);
        app(SDL_APP_DIDENTERBACKGROUND);
        window(a, SDL_WINDOWEVENT_FOCUS_GAINED);
        SDL_Event e = {.type = SDL_KEYDOWN};
        e.key.windowID = SDL_GetWindowID(focused);
        assert(SDL_PushEvent(&e) == 1);
        expect(a, 4);
        expect(b, 4);
        empty();
        assert(!capture_owner && !text_owner);
        assert(bs_window_suspended(a) && bs_window_suspended(b));
        assert(!bs_window_capture(a, 1) && !bs_window_text(a, 1));
        assert(bs_window_metrics(a, words, 12) && !words[7] && !words[8] && !words[9]);
        window(a, SDL_WINDOWEVENT_MINIMIZED);
        window(a, SDL_WINDOWEVENT_HIDDEN);
        app(SDL_APP_DIDENTERFOREGROUND);
        window(a, SDL_WINDOWEVENT_RESTORED);
        empty();
        assert(bs_window_suspended(a) && !bs_window_suspended(b));
        window(a, SDL_WINDOWEVENT_SHOWN);
        expect(a, 5);
        empty();
        assert(!bs_window_suspended(a) && bs_window_capture(a, 1));
        fail_unlock = 1;
        bs_window_close(a);
        while (bs_window_poll_any(words, 6)) {}
        focused = bs_window_borrow(b);
        assert(bs_window_suspended(a) && bs_window_capture(b, 1));
        fail_unlock = 0;
        app(SDL_APP_DIDENTERBACKGROUND);
        expect(b, 4);
        empty();
        app(SDL_APP_TERMINATING);
        expect(b, 7);
        focused = NULL;
        bs_window_close(b);
    }
}
