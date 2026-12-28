// Run with SDL_VIDEODRIVER=dummy. The display integration test uses actual X11 input.
#include <assert.h>
#include <SDL2/SDL.h>
#include "window.h"

static void key(uint32_t owner, int code) {
    SDL_Event e = {0};
    e.type = SDL_KEYDOWN;
    e.key.windowID = SDL_GetWindowID(bs_window_borrow(owner));
    e.key.keysym.scancode = code;
    assert(SDL_PushEvent(&e) == 1);
}

int main(void) {
    uint32_t a = bs_window_create(320, 200, 0);
    uint32_t b = bs_window_create(640, 400, 3);
    assert(a && b && a != b && !bs_window_create(20, 20, 8));
    assert(!(SDL_GetWindowFlags(bs_window_borrow(a)) & SDL_WINDOW_RESIZABLE));
    assert(SDL_GetWindowFlags(bs_window_borrow(b)) & SDL_WINDOW_RESIZABLE);
    int32_t words[6];
    while (bs_window_poll_any(words, 6)) {}
    key(b, 8);
    key(a, 9);
    key(b, 10);
    assert(bs_window_poll(a, words, 5) && words[1] == 9);
    assert(!bs_window_poll_any(words, 5));
    assert(bs_window_poll_any(words, 6) && words[1] == 8 && (uint32_t)words[5] == b);
    assert(bs_window_poll_any(words, 6) && words[1] == 10 && (uint32_t)words[5] == b);
    while (bs_window_poll_any(words, 6)) {}
    for (int i = 0; i < 700; ++i) key(b, i % 26 + 4);
    key(a, 41);
    assert(!bs_window_poll(a, words, 5));
    uint64_t pressure[5];
    assert(!bs_window_pressure(b,pressure,4));
    assert(bs_window_pressure(b,pressure,5));
    assert(pressure[0]==512 && pressure[1]==512 && pressure[2]==512 && pressure[3]==1);
    assert(pressure[4]<=bs_window_now_ns());
    for (int i = 0; i < 700; ++i) {
        assert(bs_window_poll_any(words, 6));
        assert((uint32_t)words[5] == b && words[1] == i % 26 + 4);
    }
    assert(bs_window_poll(a, words, 5) && words[1] == 41);
    while (bs_window_poll_any(words, 6)) {}
    SDL_Event quit = {.type = SDL_QUIT};
    assert(SDL_PushEvent(&quit) == 1);
    assert(bs_window_poll(b, words, 5) && words[0] == 7);
    assert(bs_window_poll(a, words, 5) && words[0] == 7);
    bs_window_close(a);
    assert(!bs_window_borrow(a) && bs_window_borrow(b));
    assert(bs_window_pressure(b,pressure,5) && pressure[0]==0 && pressure[3]==1);
    bs_window_close(b);
    assert(!bs_window_pressure(b,pressure,5));
    uint32_t c = bs_window_open(100, 100);
    assert(c && c != a && c != b);
    bs_window_close(a);
    assert(bs_window_borrow(c));
    bs_window_close(c);
}
