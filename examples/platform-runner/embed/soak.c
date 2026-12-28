// Linux-only stress consumer. Run in run.sh's temporary directory on Xvfb.
#include <assert.h>
#include <dirent.h>
#include <stdio.h>
#include <string.h>
#include <unistd.h>
#include <SDL2/SDL.h>
#include "pulse.h"
#include "window.h"
#include "files.h"

#define SIZE 164001
#define FRAMES 24

static int entries(const char *path) {
    DIR *d=opendir(path);
    assert(d);
    int n=0;
    while (readdir(d)) n++;
    assert(!closedir(d));
    return n-2;
}

static int64_t begin(uint32_t root) {
    return bs_files_begin(root,(const uint8_t *)"sample",6,SIZE);
}

static void draw(uint32_t id,int held) {
    SDL_Window *win=bs_window_borrow(id);
    SDL_Surface *surface=SDL_GetWindowSurface(win);
    assert(surface);
    assert(!SDL_FillRect(surface,NULL,SDL_MapRGB(surface->format,held?255:0,100,128)));
    assert(!SDL_UpdateWindowSurface(win));
}

static void cycle(uint32_t peer,uint32_t root,int iteration) {
    uint32_t view=bs_window_open(160,100);
    assert(view && view!=peer);
    int32_t words[6];
    while (bs_window_poll_any(words,6)) {}
    int pad=SDL_JoystickAttachVirtual(SDL_JOYSTICK_TYPE_GAMECONTROLLER,6,15,0);
    assert(pad>=0);
    uint8_t bytes[16384], log[8208], config[]={'K','4'};
    size_t used=pulse_begin(log,sizeof log), offset=0;
    uint32_t state[3]={0};
    int64_t token=begin(root);
    assert(token>0);
    int added=0,removed=0,eof=0;
    uint64_t last=0;
    for (int i=0;i<FRAMES;i++) {
        SDL_Event key={.key={.type=i%2 ? SDL_KEYUP : SDL_KEYDOWN,
            .windowID=SDL_GetWindowID(bs_window_borrow(view))}};
        key.key.keysym.scancode=SDL_SCANCODE_K;
        assert(SDL_PushEvent(&key)==1);
        if (i==1) {
            assert(bs_files_cancel(token)==1 && bs_files_poll(token,bytes,sizeof bytes)==-8);
            assert(bs_files_release(token)==1 && bs_files_poll(token,bytes,sizeof bytes)==-5);
            token=begin(root);
            assert(token>0);
        }
        if (i==12) {
            SDL_SetWindowSize(bs_window_borrow(view),180,110);
            assert(!SDL_JoystickDetachVirtual(pad));
        }
        uint64_t stamp;
        while ((stamp=bs_window_poll_any(words,6))) {
            assert(stamp>=last);
            last=stamp;
            if ((uint32_t)words[5]!=view) continue;
            if (words[0]==17) added++;
            if (words[0]==18) removed++;
            if (words[0]==1 || words[0]==2) {
                used=pulse_append(log,sizeof log,config,2,words[0],words[1],stamp-1);
                assert(used);
            }
        }
        assert(pulse_score(config,2,log,used,0,state,3)==1);
        if (i && !eof) {
            int64_t n=bs_files_poll(token,bytes,sizeof bytes);
            assert(n>=0 || n==-7);
            for (int j=0;j<n;j++) assert(bytes[j]==(uint8_t)offset++);
            if (!n) eof=1;
        }
        draw(view,state[2]);
        draw(peer,iteration%2);
        SDL_Delay(16);
    }
    assert(state[0]==12 && state[1]==12 && !state[2]);
    assert(added==1 && removed==1 && eof && offset==SIZE);
    assert(bs_files_release(token)==1 && bs_files_cancel(token)==-5);
    bs_window_close(view);
    assert(!bs_window_borrow(view) && !bs_window_capture(view,1));
    draw(peer,0);
}

int main(int argc,char **argv) {
    assert(argc==2);
    int count=atoi(argv[1]);
    char path[4097];
    assert(getcwd(path,sizeof path));
    int64_t root=bs_files_root((uint8_t *)path,strlen(path));
    assert(root>0 && bs_files_begin(root,(uint8_t *)"../sample",9,SIZE)==-2);
    uint32_t peer=bs_window_open(200,120);
    assert(peer);
    int files=0,tasks=0;
    for (int i=1;i<=count;i++) {
        cycle(peer,root,i);
        if (i==1 || i%16==0 || i==count) {
            int current=entries("/proc/self/fd"), threads=entries("/proc/self/task");
            if (i==1) { files=current; tasks=threads; }
            printf("Linux cycles=%d frames=%d fds=%d threads=%d\n",i,i*FRAMES,current,threads);
            fflush(stdout);
            assert(current==files && threads==tasks);
        }
    }
    assert(bs_files_close(root)==1 && begin(root)==-5);
    bs_window_close(peer);
}
