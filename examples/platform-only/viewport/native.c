// Application-owned SDL software presentation. Reacquire after every resize.
#include <SDL2/SDL.h>
#include <stdio.h>
#include "view.h"
#include "window.h"

static int run(uint32_t id) {
    SDL_Window *window = bs_window_borrow(id);
    SDL_SetWindowTitle(window, "Viewport");
    int32_t x = -1, y = -1, event[5], metrics[12], rect[8];
    for (;;) {
        while (bs_window_poll(id, event, 5)) {
            switch (event[0]) {
            case 7: return 0;
            case 1: if (event[1] == SDL_SCANCODE_ESCAPE) return 0; break;
            case 3: case 11: case 12: x = event[1]; y = event[2]; break;
            case 4: case 6: case 8: case 13: case 19: case 28: x = y = -1; break;
            }
        }
        SDL_Delay(16);
        if (!bs_window_metrics(id, metrics, 12)) return 1;
        int state = bs_view_layout(metrics, 12, x, y, rect, 8);
        if (state < 0) continue;
        SDL_Surface *s = SDL_GetWindowSurface(window);
        if (!s) return 1;
        if (s->w != metrics[7] || s->h != metrics[8]) continue;
        SDL_Rect area = {rect[0], rect[1], rect[2], rect[3]};
        Uint32 color = state ? SDL_MapRGB(s->format, 72, 174, 160)
                             : SDL_MapRGB(s->format, 68, 84, 112);
        if (SDL_FillRect(s, NULL, SDL_MapRGB(s->format, 16, 23, 37)) ||
            SDL_FillRect(s, &area, color)) return 1;
        if (state == 2) {
            SDL_Rect marker = {rect[4]-7, rect[5]-7, 15, 15};
            SDL_SetClipRect(s, &area);
            if (SDL_FillRect(s, &marker, SDL_MapRGB(s->format, 255, 228, 131))) return 1;
            SDL_SetClipRect(s, NULL);
        }
        if (SDL_UpdateWindowSurface(window)) return 1;
    }
}

int main(void) {
    uint32_t id = bs_window_create(640, 480, 3);
    int result = id ? run(id) : 1;
    if (result) fprintf(stderr, "%s\n", SDL_GetError());
    if (id) bs_window_close(id);
    return result;
}
