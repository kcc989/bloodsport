// Minimal SDL2 consumer of native Blood line lists. No Detour includes.
#include <SDL2/SDL.h>
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdio>
#include <cstring>

struct Motion { float x,z,vx,vz,dx,dz,radius; };
struct Point { float x,y,z; };
struct Line { Point a,b; Uint32 kind,tag; };
extern "C" int bs_inspect(Uint32, Uint32, Uint64*, size_t, Motion*, size_t, Line*, size_t);

int main(int argc, char** argv) {
    const bool check = argc == 2 && !std::strcmp(argv[1],"--check");
    if (SDL_Init(SDL_INIT_VIDEO)) return std::fprintf(stderr,"%s\n",SDL_GetError()), 1;
    SDL_Window* win = SDL_CreateWindow("Crowd routes",SDL_WINDOWPOS_CENTERED,SDL_WINDOWPOS_CENTERED,
                                       720,720,SDL_WINDOW_RESIZABLE);
    SDL_Renderer* r = win ? SDL_CreateRenderer(win,-1,SDL_RENDERER_SOFTWARE) : nullptr;
    if (!r) {
        std::fprintf(stderr,"%s\n",SDL_GetError());
        SDL_DestroyWindow(win);
        SDL_Quit();
        return 1;
    }
    SDL_RenderSetLogicalSize(r,720,720);
    Uint64 handle = 0;
    std::array<Motion,16> actors{};
    std::array<Line,1024> lines{};
    bool blocked = false, paused = false, quit = false, portals = true;
    auto call = [&](unsigned op) {
        return bs_inspect(op,blocked,&handle,1,actors.data(),actors.size(),lines.data(),lines.size());
    };
    bool ok = call(0) == 0;
    int frame = 0, focus = 0, peak = 0, diverted = 0;
    Uint64 ticks = 0;
    auto pixel = [](float v){ return 360+int(std::round(v*35)); };
    while (ok && !quit && frame < 480) {
        SDL_Event event;
        bool step = false;
        while (SDL_PollEvent(&event)) {
            if (event.type == SDL_QUIT) quit = true;
            if (event.type != SDL_KEYDOWN) continue;
            switch (event.key.keysym.sym) {
            case SDLK_ESCAPE: quit = true; break;
            case SDLK_SPACE: paused = !paused; break;
            case SDLK_n: step = true; break;
            case SDLK_TAB: focus = (focus+1)%16; break;
            case SDLK_p: portals = !portals; break;
            }
        }
        if (paused && !step) { SDL_Delay(10); continue; }
        if (frame == 30 || frame == 130) {
            const auto old = handle;
            blocked = frame == 30;
            if (call(blocked ? 2 : 3) || handle == old) { ok = false; break; }
        }
        const auto before = actors;
        const Uint64 start = SDL_GetPerformanceCounter();
        const int count = call(1);
        ticks += SDL_GetPerformanceCounter()-start;
        if (count <= 0 || count > int(lines.size())) { ok = false; break; }
        peak = std::max(peak,count);
        SDL_SetRenderDrawColor(r,13,32,39,255);
        SDL_RenderClear(r);
        if (blocked) {
            SDL_SetRenderDrawColor(r,195,82,57,255);
            SDL_Rect box{330,330,60,60};
            SDL_RenderFillRect(r,&box);
        }
        int routes = 0;
        for (int i=0; i<count; ++i) {
            const auto& l = lines[i];
            if (l.kind == 1 && !portals) continue;
            if (l.kind == 0) SDL_SetRenderDrawColor(r,255,178,100,255);
            else if (l.kind == 1) SDL_SetRenderDrawColor(r,39,69,76,255);
            else {
                if (l.kind != 2 || l.tag >= actors.size()) { ok = false; break; }
                ++routes;
                if (int(l.tag)==focus) SDL_SetRenderDrawColor(r,241,248,114,255);
                else SDL_SetRenderDrawColor(r,66,146,154,255);
            }
            SDL_RenderDrawLine(r,pixel(l.a.x),pixel(l.a.z),pixel(l.b.x),pixel(l.b.z));
        }
        if (blocked && routes>16) ++diverted;
        for (int i=0; i<16; ++i) {
            const auto& a = before[i];
            if (i==focus) SDL_SetRenderDrawColor(r,241,248,114,255);
            else SDL_SetRenderDrawColor(r,191,237,230,255);
            for (int y=-8;y<=8;y++) {
                int dx=int(std::sqrt(64-y*y));
                SDL_RenderDrawLine(r,pixel(a.x)-dx,pixel(a.z)+y,pixel(a.x)+dx,pixel(a.z)+y);
            }
        }
        if (check && (frame==30 || frame==130)) {
            Uint32 color = 0;
            SDL_Rect probe{360,360,1,1};
            if (SDL_RenderReadPixels(r,&probe,SDL_PIXELFORMAT_ARGB8888,&color,4) ||
                ((color & 0xffffff)==0xc35239) != blocked) ok = false;
        }
        char title[160];
        std::snprintf(title,sizeof title,"Frame %d   |   Actor %d   |   %d segments   |   Space pause   N step   Tab actor   P portals",
                      frame,focus,routes);
        SDL_SetWindowTitle(win,title);
        SDL_RenderPresent(r);
        if (!check) SDL_Delay(50);
        ++frame;
    }
    if (handle && call(4)) ok = false;
    if (check && (frame!=480 || !diverted || call(4)!=-4)) ok = false;
    std::printf("%d frames, peak %d lines, %d detour frames, %.1f us per Blood step\n",
                frame,peak,diverted,1e6*ticks/SDL_GetPerformanceFrequency()/std::max(1,frame));
    SDL_DestroyRenderer(r);
    SDL_DestroyWindow(win);
    SDL_Quit();
    return ok ? 0 : 1;
}
