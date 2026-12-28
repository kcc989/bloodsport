#include <stddef.h>
#include <stdio.h>

extern void bs_phase(float *frames, size_t length);

int main(void) {
    float frames[] = {-10, 0, 15, 60, 80};
    const float expected[] = {0, 0, 0.25f, 1, 1};
    const size_t length = sizeof frames / sizeof *frames;
    bs_phase(frames, length);
    for (size_t i = 0; i < length; ++i)
        if (frames[i] != expected[i]) return 1;
    puts("Native C frame buffer passed");
    return 0;
}
