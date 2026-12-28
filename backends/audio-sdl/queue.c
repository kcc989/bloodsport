// Single application-thread owner. SDL copies queued bytes before returning.
#include <SDL2/SDL.h>
#include <math.h>
#include <stdint.h>

static SDL_AudioDeviceID device;
static uint64_t generation;

// SDL may notify on a worker thread. Never enter Blood or consume the
// application's event queue here. One dirty bit coalesces topology changes.
static SDL_atomic_t changed, removed, watched;
static int SDLCALL observe(void *unused, SDL_Event *event) {
    (void)unused;
    if ((event->type == SDL_AUDIODEVICEADDED || event->type == SDL_AUDIODEVICEREMOVED)
            && !event->adevice.iscapture) {
        if (event->type == SDL_AUDIODEVICEREMOVED &&
                event->adevice.which == (Uint32)SDL_AtomicGet(&watched))
            SDL_AtomicSet(&removed, 1);
        SDL_AtomicSet(&changed, 1);
    }
    return 1;
}

static int lost(void) {
    return SDL_AtomicGet(&removed) || SDL_GetAudioDeviceStatus(device) == SDL_AUDIO_STOPPED;
}

static int valid(uint64_t id) { return device && id == generation; }

uint64_t bs_pcm_open(void) {
    if (device || generation == UINT64_MAX || SDL_InitSubSystem(SDL_INIT_AUDIO)) return 0;
    SDL_AudioSpec want = {0};
    want.freq = 48000;
    want.format = AUDIO_F32SYS;
    want.channels = 2;
    want.samples = 512;
    device = SDL_OpenAudioDevice(NULL, 0, &want, NULL, 0);
    if (!device) {
        SDL_QuitSubSystem(SDL_INIT_AUDIO);
        return 0;
    }
    SDL_AtomicSet(&changed, 0);
    SDL_AtomicSet(&removed, 0);
    SDL_AtomicSet(&watched, (int)device);
    SDL_AddEventWatch(observe, NULL);
    return ++generation;
}

int32_t bs_pcm_state(uint64_t id) {
    if (!valid(id)) return -1;
    if (lost()) return 0;
    return SDL_GetAudioDeviceStatus(device) == SDL_AUDIO_PAUSED ? 1 : 2;
}

int32_t bs_pcm_changed(uint64_t id) {
    if (!valid(id)) return -1;
    return SDL_AtomicSet(&changed, 0);
}

int32_t bs_pcm_clear(uint64_t id) {
    if (!valid(id) || lost()) return -1;
    SDL_ClearQueuedAudio(device);
    return 0;
}

int32_t bs_pcm_frames(uint64_t id) {
    if (!valid(id)) return -1;
    return (int32_t)(SDL_GetQueuedAudioSize(device) / (2 * sizeof(float)));
}

int32_t bs_pcm_submit(uint64_t id, const float *samples, size_t count) {
    if (!valid(id)) return -1;
    if (lost()) return -5;
    if (!samples || !count || count % 2 || count > 96000) return -2;
    if (count / 2 + bs_pcm_frames(id) > 48000) return -3;
    for (size_t i = 0; i < count; ++i)
        if (!isfinite(samples[i]) || fabsf(samples[i]) > 1.0f) return -2;
    return SDL_QueueAudio(device, samples, (Uint32)(count * sizeof(float))) ? -4 : 0;
}

int32_t bs_pcm_pause(uint64_t id, int32_t paused) {
    if (!valid(id)) return -1;
    if (lost()) return -5;
    SDL_PauseAudioDevice(device, paused);
    return 0;
}

int32_t bs_pcm_close(uint64_t id) {
    if (!valid(id)) return -1;
    SDL_DelEventWatch(observe, NULL);
    SDL_AtomicSet(&watched, 0);
    SDL_CloseAudioDevice(device);
    device = 0;
    SDL_QuitSubSystem(SDL_INIT_AUDIO);
    return 0;
}

// The sole producer requests an explicit pause and discard. Pausing first
// makes the returned count stable against consumption by the device thread.
int32_t bs_pcm_reset(uint64_t id) {
    if (!valid(id)) return -1;
    if (lost()) return -5;
    SDL_PauseAudioDevice(device, 1);
    if (lost()) return -5;
    int32_t count = bs_pcm_frames(id);
    SDL_ClearQueuedAudio(device);
    return count;
}
