// Present the caller's 108 by 54 indexed frame. No desktop or screen reads.
#include <SDL2/SDL.h>
#include "window.h"

int panel(uint32_t id, const uint8_t *pixels, const uint8_t *rgb) {
    SDL_Window *window = bs_window_borrow(id);
    SDL_Surface *surface = SDL_GetWindowSurface(window);
    if (!surface) return 0;
    uint32_t colors[11];
    for (int i=0; i<11; ++i)
        colors[i] = SDL_MapRGB(surface->format, rgb[i*3], rgb[i*3+1], rgb[i*3+2]);
    for (int i=0; i<108*54; ++i) {
        SDL_Rect dot = {i%108*6, i/108*6, 6, 6};
        if (pixels[i]>=11 || SDL_FillRect(surface, &dot, colors[pixels[i]])) return 0;
    }
    return SDL_UpdateWindowSurface(window)==0;
}
