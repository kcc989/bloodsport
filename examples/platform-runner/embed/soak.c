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

// Keep one ticket source across remounts. The test deliberately defers
// delivery of already requested data independently of transport cancellation.
typedef struct { uint64_t ticket; int64_t job; } Pending;
static platform_ReloadState reload;
static uint8_t live[2];
static Pending deferred;
static int rejected;

static Pending request(uint32_t root,const char *name) {
    Pending p={pulse_request(&reload,1),bs_files_begin(root,(const uint8_t *)name,strlen(name),2)};
    assert(p.ticket && p.job>0);
    return p;
}

static void cancel_deferred(void) {
    uint8_t unused[2]={0};
    assert(pulse_commit(&reload,1,deferred.ticket,-8,unused,2,live,2)==-8);
}

static void finish(Pending p,int expected) {
    uint8_t bytes[2];
    int used=0;
    for (int wait=0;wait<2000;wait++) {
        uint8_t chunk[2];
        int n=bs_files_poll(p.job,chunk,sizeof chunk);
        if (n==-7) { SDL_Delay(1); continue; }
        assert(n>=0 && used+n<=2);
        if (!n) {
            assert(used==2 && bs_files_release(p.job)==1);
            assert(pulse_commit(&reload,1,p.ticket,used,bytes,used,live,2)==expected);
            if (expected==-5) rejected++;
            return;
        }
        memcpy(bytes+used,chunk,n);
        used+=n;
    }
    assert(0 && "reload timed out");
}

static uint8_t blue(void) { return live[0]=='1' ? 25 : live[0]=='9' ? 225 : 128; }

static void draw(uint32_t id,int held,uint8_t color) {
    SDL_Window *win=bs_window_borrow(id);
    SDL_Surface *surface=SDL_GetWindowSurface(win);
    assert(surface);
    assert(!SDL_FillRect(surface,NULL,SDL_MapRGB(surface->format,held?255:0,100,color)));
    uint8_t pixel[4];
    assert(!SDL_LockSurface(surface));
    assert(!SDL_ConvertPixels(1,1,surface->format->format,surface->pixels,surface->pitch,
                              SDL_PIXELFORMAT_RGBA32,pixel,4));
    SDL_UnlockSurface(surface);
    assert(pixel[2]==color);
    assert(!SDL_UpdateWindowSurface(win));
}

static void cycle(uint32_t peer,uint32_t root,int iteration) {
    uint32_t view=bs_window_open(160,100);
    assert(view && view!=peer && (bs_window_devices(view)&1));
    uint8_t previous=blue(), next=iteration%2 ? 25 : 225;
    if (deferred.ticket) finish(deferred,-5);
    Pending invalid=request(root,"bad"), winner={0};
    const char *late=iteration%2 ? "high" : "low";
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
        if (i==3) finish(invalid,-1);
        if (i==4) deferred=request(root,late);
        if (i==9) cancel_deferred();
        if (i==10) winner=request(root,iteration%2 ? "low" : "high");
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
        if (i==15) finish(deferred,-5);
        if (i==18) finish(winner,1);
        if (i==21) deferred=request(root,late);
        assert(blue()==(i<18 ? previous : next));
        draw(view,state[2],blue());
        draw(peer,iteration%2,128);
        SDL_Delay(16);
    }
    assert(state[0]==12 && state[1]==12 && !state[2]);
    assert(added==1 && removed==1 && eof && offset==SIZE);
    assert(bs_files_release(token)==1 && bs_files_cancel(token)==-5);
    cancel_deferred();
    assert(pulse_revision(&reload,1)==(uint64_t)iteration);
    bs_window_close(view);
    assert(!bs_window_borrow(view) && !bs_window_capture(view,1));
    draw(peer,0,128);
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
    finish(deferred,-5);
    assert(rejected==2*count);
    int finalFiles=entries("/proc/self/fd"), finalTasks=entries("/proc/self/task");
    assert(finalFiles==files-1 && finalTasks==tasks-1);
    printf("Linux applied=%d stale=%d drained fds=%d threads=%d\n",count,rejected,finalFiles,finalTasks);
    assert(bs_files_close(root)==1 && begin(root)==-5);
    bs_window_close(peer);
}
