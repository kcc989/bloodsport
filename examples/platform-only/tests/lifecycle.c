// SDL dummy has no focus or hardware pointer lock. Use the real SDL queue with
// deterministic focus and an injected driver failure when unlocking.
#include <assert.h>
#include <SDL2/SDL.h>
static SDL_Window *focused;
static int fail_unlock;
static SDL_Window *focus(void) { return focused; }
static int relative(SDL_bool enabled) { return !enabled && fail_unlock ? -1 : 0; }
static int no_mode;
static int test_display_mode(int index, SDL_DisplayMode *out) {
    if (no_mode) { out->w = 999; return -1; }
    return SDL_GetCurrentDisplayMode(index,out);
}
static uint64_t fake_time;
static uint64_t ticks(void) { return fake_time ? fake_time : SDL_GetTicks64(); }
static SDL_Rect submitted;
static void record_region(const SDL_Rect *rect) { submitted = *rect; }
#define SDL_SetTextInputRect record_region
#define SDL_GetTicks64 ticks
#define SDL_GetCurrentDisplayMode test_display_mode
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
        fake_time = 900;
        assert(bs_window_now_ns()==900000000);
        fake_time = 800;
        assert(bs_window_now_ns()==900000000);
        fake_time = 901;
        assert(bs_window_now_ns()==901000000);
        fake_time = 0;
        while (bs_window_poll_any(words, 6)) {}
        focused = bs_window_borrow(a);
        no_mode = 1;
        assert(bs_window_metrics(a,words,12) && words[0]==-1 && !words[1] && !words[2]);
        assert(words[5]==100 && words[6]==100);
#if SDL_VERSION_ATLEAST(2, 26, 0)
        assert(words[7]>0 && words[8]>0);
#endif
        no_mode = 0;
        assert(bs_window_metrics(a,words,12) && words[0]>=0 && words[2]>0);
        SDL_Event wheel = {.type = SDL_MOUSEWHEEL};
        wheel.wheel.windowID = SDL_GetWindowID(focused);
        wheel.wheel.preciseX = -0.5f;
        wheel.wheel.preciseY = 1.25f;
        assert(SDL_PushEvent(&wheel) == 1);
        assert(bs_window_poll_any(words, 6));
        empty();
        assert(words[0] == 27 && words[1] == -128 && words[2] == -320 && (uint32_t)words[5] == a);
        wheel.wheel.direction = SDL_MOUSEWHEEL_FLIPPED;
        assert(SDL_PushEvent(&wheel) == 1);
        assert(bs_window_poll(a, words, 5));
        assert(words[0] == 27 && words[1] == 128 && words[2] == 320);
        empty();
        SDL_Event finger = {.type = SDL_FINGERDOWN};
        finger.tfinger.windowID = wheel.wheel.windowID;
        finger.tfinger.touchId = 1;
        finger.tfinger.x = 0.5f;
        finger.tfinger.y = 0.25f;
        for (int id = 1; id <= 2; id++) {
            finger.tfinger.fingerId = id;
            assert(SDL_PushEvent(&finger) == 1);
            assert(bs_window_poll_any(words, 6));
            assert(words[0] == 11 && words[1] == 50 && words[2] == 25 && words[3] == id);
            empty();
        }
        finger.type = SDL_FINGERMOTION;
        finger.tfinger.x = 1.0f;
        finger.tfinger.y = -0.001f;
        assert(SDL_PushEvent(&finger) == 1 && bs_window_poll(a, words, 5));
        assert(words[0] == 12 && words[1] == 99 && words[2] == -1);
        empty();
        assert(bs_window_confine(a,1)==-2 && bs_window_confine(b,1)==-3);
        assert(bs_window_confine(a,2)==-1 && bs_window_confine(a,0)==1);
        assert(!bs_window_suspended(a) && bs_window_capture(a, 1));
        assert(bs_window_hide_cursor(a,1));
        assert(bs_window_pointer_state(a)==3 && !(bs_window_pointer_state(b)&2));
        assert(bs_window_confine(a,1)==-5);
        assert(!bs_window_capture(b,0));
        assert(!bs_window_text_region(a,1,2,3,4));
        assert(bs_window_text(a, 1));
        assert(bs_window_text_region(a,95,94,5,6));
        assert(!bs_window_text_region(b,1,2,3,4));
        assert(!bs_window_text_region(a,-1,2,3,4));
        assert(!bs_window_text_region(a,1,2,0,4));
        assert(!bs_window_text_region(a,1,2,INT32_MAX,4));
        assert(!bs_window_text_region(a,1,99,3,2));
        assert(submitted.x==95 && submitted.y==94 && submitted.w==5 && submitted.h==6);
        focused = bs_window_borrow(b);
        assert(!bs_window_text_region(a,0,0,1,1));
        window(a, SDL_WINDOWEVENT_FOCUS_LOST);
        window(b, SDL_WINDOWEVENT_FOCUS_GAINED);
        expect(a,4);
        expect(b,5);
        empty();
        assert(!submitted.w && !text_owner && !capture_owner);
        assert(bs_window_text(b,1) && bs_window_text_region(b,120,1,5,5));
        focused = bs_window_borrow(a);
        window(b, SDL_WINDOWEVENT_FOCUS_LOST);
        window(a, SDL_WINDOWEVENT_FOCUS_GAINED);
        expect(b,4);
        expect(a,5);
        empty();
        assert(bs_window_text(a,1) && bs_window_capture(a,1));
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
        assert(bs_window_pointer_state(a)==1);
        assert(bs_window_hide_cursor(a,0) && bs_window_pointer_state(a)==0);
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
        finger.type = SDL_FINGERMOTION;
        finger.tfinger.x = 1.01f;
        finger.tfinger.y = 0.0f;
        assert(SDL_PushEvent(&finger) == 1 && bs_window_poll(a, words, 5));
        assert(words[0] == 12 && words[1] == 100 && words[2] == 0);
        empty();
        assert(!bs_window_suspended(a) && bs_window_capture(a, 1));
        fail_unlock = 1;
        bs_window_close(a);
        assert(bs_window_pointer_state(a)==-1);
        assert(bs_window_confine(a,1)==-4);
        while (bs_window_poll_any(words, 6)) {}
        focused = bs_window_borrow(b);
        assert(bs_window_suspended(a) && bs_window_capture(b, 1));
        assert(bs_window_text(b,1) && bs_window_text_region(b,20,20,1,16));
        assert(!bs_window_text_region(a,0,0,1,1) && submitted.x==20);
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
