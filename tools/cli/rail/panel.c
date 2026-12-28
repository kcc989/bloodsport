// Draw only the app's indexed pixels. Optional readback uses the app surface.
#include <SDL2/SDL.h>
#include "window.h"

int panel(uint32_t id, const uint8_t *pixels, const uint8_t *rgb, uint8_t *out) {
    SDL_Window *window = bs_window_borrow(id);
    SDL_Surface *screen = window ? SDL_GetWindowSurface(window) : NULL;
    if (!screen) return 0;
    SDL_Surface *app = SDL_CreateRGBSurfaceWithFormat(0,108,54,32,SDL_PIXELFORMAT_RGBA32);
    if (!app) return 0;
    uint32_t colors[11];
    for (int i=0; i<11; ++i)
        colors[i] = SDL_MapRGB(app->format, rgb[i*3], rgb[i*3+1], rgb[i*3+2]);
    int ok = 1;
    for (int i=0; i<108*54; ++i) {
        if (pixels[i]>=11) { ok=0; break; }
        uint8_t *line = (uint8_t *)app->pixels + i/108*app->pitch;
        ((uint32_t *)line)[i%108] = colors[pixels[i]];
    }
    ok = ok && !SDL_BlitScaled(app,NULL,screen,NULL) && !SDL_UpdateWindowSurface(window);
    if (ok && out)
        ok = !SDL_ConvertPixels(108,54,app->format->format,app->pixels,app->pitch,SDL_PIXELFORMAT_RGB24,out,324);
    SDL_FreeSurface(app);
    return ok;
}
