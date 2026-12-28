// SDL dummy has no keyboard focus. Supply only the focus query and use the
// real SDL text state and queue, including SDL-owned extended editing strings.
#include <assert.h>
#include <SDL2/SDL.h>
static SDL_Window *focused;
static SDL_Window *focus(void) { return focused; }
#define SDL_GetKeyboardFocus focus
#include "../../../backends/platform-native/window.c"

int main(void) {
    uint32_t a = bs_window_open(200, 100), b = bs_window_open(200, 100);
    assert(a && b && !bs_window_text(a, 1));
    int32_t words[7];
    uint8_t bytes[128];
    while (bs_window_poll_entry(words, 7, bytes, sizeof bytes)) {}
    focused = bs_window_borrow(a);
    assert(bs_window_text(a, 1) && !bs_window_text(b, 1));
    uint32_t id = SDL_GetWindowID(focused);
    SDL_Event edit = {.type = SDL_TEXTEDITING};
    edit.edit.windowID = id;
    edit.edit.start = 1;
    edit.edit.length = 2;
    strcpy(edit.edit.text, "に");
    assert(SDL_PushEvent(&edit) == 1);
    SDL_Event key = {.type = SDL_KEYDOWN};
    key.key.windowID = SDL_GetWindowID(bs_window_borrow(b));
    key.key.keysym.scancode = SDL_SCANCODE_A;
    assert(SDL_PushEvent(&key) == 1);
    SDL_Event commit = {.type = SDL_TEXTINPUT};
    commit.text.windowID = id;
    strcpy(commit.text.text, "日本🐾");
    assert(SDL_PushEvent(&commit) == 1);
    assert(!bs_window_poll_entry(words, 6, bytes, sizeof bytes));
    uint64_t stamp = bs_window_poll_entry(words, 7, bytes, 1);
    assert(stamp && words[0] == 23 && words[6] == 3 && (uint32_t)words[5] == a);
    assert(bs_window_poll_entry(words, 7, bytes, sizeof bytes) == stamp);
    assert(words[0] == 21 && words[1] == 1 && words[2] == 2 && !memcmp(bytes, "に", 3));
    assert(bs_window_poll_entry(words, 7, bytes, sizeof bytes) >= stamp);
    assert(words[0] == 1 && words[1] == 4 && (uint32_t)words[5] == b);
    assert(bs_window_poll_entry(words, 7, bytes, sizeof bytes) >= stamp);
    assert(words[0] == 20 && words[6] == 10 && !memcmp(bytes, "日本🐾", 10));
#if SDL_VERSION_ATLEAST(2, 0, 22)
    while (bs_window_poll_entry(words, 7, bytes, sizeof bytes)) {}
    SDL_Event ext = {.type = SDL_TEXTEDITING_EXT};
    ext.editExt.windowID = id;
    const char *long_text = "長い入力候補を省略せずに返す";
    ext.editExt.text = SDL_strdup(long_text);
    assert(SDL_PushEvent(&ext) == 1);
    assert(bs_window_poll_entry(words, 7, bytes, sizeof bytes));
    assert(words[0] == 21 && (size_t)words[6] == strlen(long_text));
    assert(!memcmp(bytes, long_text, strlen(long_text)));
#endif
    while (bs_window_poll_entry(words, 7, bytes, sizeof bytes)) {}
    assert(SDL_PushEvent(&commit) == 1 && SDL_PushEvent(&key) == 1);
    assert(bs_window_poll_entry(words, 7, NULL, 0) && words[0] == 23);
    assert(!bs_window_discard_text(b) && bs_window_discard_text(a));
    assert(!bs_window_discard_text(a));
    assert(bs_window_poll_entry(words, 7, bytes, sizeof bytes) && words[0] == 1);
    while (bs_window_poll_entry(words, 7, bytes, sizeof bytes)) {}
    SDL_Event blur = {.type = SDL_WINDOWEVENT};
    blur.window.windowID = id;
    blur.window.event = SDL_WINDOWEVENT_FOCUS_LOST;
    assert(SDL_PushEvent(&blur) == 1 && SDL_PushEvent(&commit) == 1);
    assert(bs_window_poll_entry(words, 7, bytes, sizeof bytes) && words[0] == 4);
    assert(!bs_window_poll_entry(words, 7, bytes, sizeof bytes));
    assert(!SDL_IsTextInputActive());
    assert(bs_window_text(a, 1));
    assert(SDL_PushEvent(&commit) == 1 && SDL_PushEvent(&key) == 1);
    assert(bs_window_poll(b, words, 5) && words[0] == 1);
    bs_window_close(a); // queued text is discarded
    assert(!SDL_IsTextInputActive() && !bs_window_text(a, 1));
    bs_window_close(b);
}
