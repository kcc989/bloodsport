#include <stdint.h>
#include <stddef.h>
#include <stdio.h>

extern uint32_t bs_phase_abi(void);
extern void bs_phase(float *frames, size_t length);

int main(void) {
    if ((bs_phase_abi() >> 16) != 1) return 1;
    bs_phase(NULL, 0);
    float frames[] = {-10, 0, 15, 60, 80};
    const float expected[] = {0, 0, 0.25f, 1, 1};
    const size_t length = sizeof frames / sizeof *frames;
    bs_phase(frames, length);
    for (size_t i = 0; i < length; ++i)
        if (frames[i] != expected[i]) return 1;
    puts("Native C frame buffer passed");
    return 0;
}
