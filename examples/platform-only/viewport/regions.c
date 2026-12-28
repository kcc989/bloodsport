// Two independent 16-slot rulers. Keep lengths only, never echo typed text.
#include <SDL2/SDL.h>
#include <stdio.h>
#include "view.h"
#include "window.h"

typedef struct {
    uint32_t id;
    int anchor, caret, length, editing, dragging;
} Editor;

static void point(Editor *e, int x, int y, int extend) {
    int32_t m[12];
    if (!bs_window_metrics(e->id,m,12) || !m[9]) return;
    int slot = bs_view_cell(m,12,x,y);
    if (slot < 0) return;
    if (!e->editing && !bs_window_text(e->id,1)) return;
    e->editing = 1;
    e->caret = SDL_min(slot,e->length);
    if (!extend) e->anchor = e->caret;
}

static int draw(Editor *e) {
    int32_t m[12], out[20];
    if (!bs_window_metrics(e->id,m,12)) return 0;
    int span = bs_view_selection(m,12,e->anchor,e->caret,out,20);
    if (span < 0) {
        if (e->editing) bs_window_text(e->id,0);
        e->editing = e->dragging = 0;
        return 1;
    }
    SDL_Window *window = bs_window_borrow(e->id);
    SDL_Surface *s = SDL_GetWindowSurface(window);
    if (!s) return 0;
    if (s->w != m[7] || s->h != m[8]) return 1;
    SDL_Rect ruler = {out[0],out[1],out[2],out[3]};
    SDL_Rect caret = {out[4],out[5],out[6],out[7]};
    if (SDL_FillRect(s,NULL,SDL_MapRGB(s->format,16,23,37)) ||
        SDL_FillRect(s,&ruler,SDL_MapRGB(s->format,68,84,112))) return 0;
    if (m[9] && e->editing) {
        if (!bs_window_text_region(e->id,out[8],out[9],out[10],out[11])) return 0;
        if (span) {
            SDL_Rect range = {out[12],out[13],out[14],out[15]};
            if (SDL_FillRect(s,&range,SDL_MapRGB(s->format,72,174,160))) return 0;
        }
        if (SDL_FillRect(s,&caret,SDL_MapRGB(s->format,255,228,131))) return 0;
    }
    return SDL_UpdateWindowSurface(window)==0;
}

static int run(Editor *a, Editor *b) {
    int32_t ev[7];
    uint8_t text[64];
    for (;;) {
        while (bs_window_poll_entry(ev,7,text,sizeof text)) {
            Editor *e = (uint32_t)ev[5]==a->id ? a : b;
            switch (ev[0]) {
            case 7: return 0;
            case 1: if (ev[1]==SDL_SCANCODE_ESCAPE) return 0; break;
            case 4: e->editing = e->dragging = 0; break;
            case 6: case 10: e->dragging = 0; break;
            case 9: {
                if (ev[1]!=1 || SDL_GetMouseFocus()!=bs_window_borrow(e->id)) break;
                int x,y;
                SDL_GetMouseState(&x,&y);
                point(e,x,y,0);
                e->dragging = e->editing;
                break;
            }
            case 3: if (e->dragging) point(e,ev[1],ev[2],1); break;
            case 20:
                if (e->editing && ev[6]==1 && text[0]>=32 && text[0]<=126) {
                    int left = SDL_min(e->anchor,e->caret), right = SDL_max(e->anchor,e->caret);
                    if (e->length-(right-left)<16) {
                        e->length += 1-(right-left);
                        e->anchor = e->caret = left+1;
                    }
                }
                SDL_memset(text,0,sizeof text);
                break;
            case 23: bs_window_discard_text(e->id); break;
            }
        }
        if (!draw(a) || !draw(b)) return 1;
        SDL_Delay(16);
    }
}

int main(void) {
    SDL_SetHint(SDL_HINT_MOUSE_FOCUS_CLICKTHROUGH, "1");
    Editor a = {.id=bs_window_create(400,300,3),.length=16};
    Editor b = {.id=bs_window_create(400,300,3),.length=16};
    int result = 1;
    if (a.id && b.id) {
        SDL_SetWindowPosition(bs_window_borrow(a.id),20,60);
        SDL_SetWindowPosition(bs_window_borrow(b.id),480,60);
        SDL_SetWindowTitle(bs_window_borrow(a.id),"Ruler A");
        SDL_SetWindowTitle(bs_window_borrow(b.id),"Ruler B");
        result = run(&a,&b);
    }
    if (result) fprintf(stderr,"%s\n",SDL_GetError());
    if (b.id) bs_window_close(b.id);
    if (a.id) bs_window_close(a.id);
    return result;
}
