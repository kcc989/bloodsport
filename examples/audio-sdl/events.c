// White-box integration test so the private SDL ID never enters the public ABI.
#include "../../backends/audio-sdl/queue.c"
#include <assert.h>

static int SDLCALL disconnect_output(void *id) {
    SDL_Event event = {0};
    event.type = SDL_AUDIODEVICEREMOVED;
    event.adevice.which = *(Uint32 *)id;
    return SDL_PushEvent(&event);
}

int main(void) {
    assert(SDL_InitSubSystem(SDL_INIT_EVENTS) == 0);
    uint64_t key = bs_pcm_open();
    assert(key != 0);
    SDL_Event event = {0};
    event.type = SDL_AUDIODEVICEADDED;
    event.adevice.iscapture = 1;
    assert(SDL_PushEvent(&event) == 1);
    assert(bs_pcm_changed(key) == 0);
    event.adevice.iscapture = 0;
    assert(SDL_PushEvent(&event) == 1);
    assert(SDL_PushEvent(&event) == 1);
    assert(bs_pcm_changed(key) == 1 && bs_pcm_changed(key) == 0);
    assert(bs_pcm_state(key) == 1);

    Uint32 id = device;
    SDL_Thread *thread = SDL_CreateThread(disconnect_output, "test-removal", &id);
    assert(thread);
    int rc = 0;
    SDL_WaitThread(thread, &rc);
    assert(rc == 1);
    assert(bs_pcm_changed(key) == 1 && bs_pcm_state(key) == 0);
    assert(SDL_HasEvent(SDL_AUDIODEVICEREMOVED));
    const float frame[2] = {0};
    assert(bs_pcm_submit(key, frame, 2) == -5);
    assert(bs_pcm_pause(key, 0) == -5);
    assert(bs_pcm_close(key) == 0);
    assert(disconnect_output(&id) == 1 && SDL_AtomicGet(&changed) == 0);
    uint64_t fresh = bs_pcm_open();
    assert(fresh && bs_pcm_state(fresh) == 1 && bs_pcm_state(key) == -1);
    assert(bs_pcm_close(fresh) == 0);
    SDL_QuitSubSystem(SDL_INIT_EVENTS);
}
