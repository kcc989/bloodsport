// A local motion preview. Studio still owns all simulation and impact data.
#include <SDL2/SDL.h>
#include "window.h"
#include "trace.h"

static float rows[1440], pcm[9600];

int preview(uint32_t id, const uint8_t *keys, int tick, int changed) {
    if (changed && !studio_motion(keys,120,rows,1440,pcm,9600)) return -1;
    SDL_Window *window=bs_window_borrow(id);
    SDL_Surface *s=SDL_GetWindowSurface(window);
    if (!s) return 0;
    SDL_FillRect(s,NULL,SDL_MapRGB(s->format,19,21,33));
    SDL_Rect ground={0,138,600,3}, marker={290+(int)(rows[12*tick]*300),
                                         118-(int)(rows[12*tick+1]*230),20,20};
    SDL_Rect elapsed={0,174,5*(tick+1),6};
    SDL_FillRect(s,&ground,SDL_MapRGB(s->format,99,109,135));
    SDL_FillRect(s,&marker,SDL_MapRGB(s->format,255,180,102));
    SDL_FillRect(s,&elapsed,SDL_MapRGB(s->format,156,224,218));
    return SDL_UpdateWindowSurface(window)==0;
}

const float *motion_data(void) { return rows; }
const float *impact_data(void) { return pcm; }
