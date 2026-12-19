/* Project-owned PCM conversion. Caller supplies separate valid buffers. */
#include <math.h>
#include <stddef.h>
#include <stdint.h>

void gemma_pcm16(const float *input, int16_t *output, size_t count) {
    for (size_t i = 0; i < count; ++i) {
        float value = input[i];
        value = isnan(value) ? 0.0f : value;
        value = value < -1.0f ? -1.0f : value;
        value = value > 1.0f ? 1.0f : value;
        output[i] = (int16_t)(value * 32767.0f);
    }
}
