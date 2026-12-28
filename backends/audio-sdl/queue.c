// Single application-thread owner. SDL copies queued bytes before returning.
#include <SDL2/SDL.h>
#include <math.h>
#include <stdint.h>

static SDL_AudioDeviceID device;
static uint64_t generation;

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
    return ++generation;
}

int32_t bs_pcm_frames(uint64_t id) {
    if (!valid(id)) return -1;
    return (int32_t)(SDL_GetQueuedAudioSize(device) / (2 * sizeof(float)));
}

int32_t bs_pcm_submit(uint64_t id, const float *samples, size_t count) {
    if (!valid(id)) return -1;
    if (!samples || !count || count % 2 || count > 96000) return -2;
    if (count / 2 + bs_pcm_frames(id) > 48000) return -3;
    for (size_t i = 0; i < count; ++i)
        if (!isfinite(samples[i]) || fabsf(samples[i]) > 1.0f) return -2;
    return SDL_QueueAudio(device, samples, (Uint32)(count * sizeof(float))) ? -4 : 0;
}

int32_t bs_pcm_pause(uint64_t id, int32_t paused) {
    if (!valid(id)) return -1;
    SDL_PauseAudioDevice(device, paused);
    return 0;
}

int32_t bs_pcm_close(uint64_t id) {
    if (!valid(id)) return -1;
    SDL_CloseAudioDevice(device);
    device = 0;
    SDL_QuitSubSystem(SDL_INIT_AUDIO);
    return 0;
}
