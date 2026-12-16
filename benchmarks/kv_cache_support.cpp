// Query ggml's Metal support without loading a model or executing inference.
#include <ggml-backend.h>
#include <ggml.h>
#include <cmath>
#include <cstdio>
#include <initializer_list>

int main() {
    ggml_backend_load_all();
    auto gpu = ggml_backend_dev_by_type(GGML_BACKEND_DEVICE_TYPE_GPU);
    if (!gpu || !ggml_backend_dev_description(gpu) || !*ggml_backend_dev_description(gpu)) {
        std::fprintf(stderr, "No GPU backend available\n");
        return 1;
    }
    auto ctx = ggml_init({1024 * 1024, nullptr, true}); // metadata only
    if (!ctx) return 1;
    std::printf("Device: %s\n", ggml_backend_dev_description(gpu));
    // E2B uses eight query heads and one KV head.
    for (int width : {256, 512}) {
        for (int tokens : {1, 128}) {
            auto q = ggml_new_tensor_4d(ctx, GGML_TYPE_F32, width, tokens, 8, 1);
            auto k = ggml_new_tensor_4d(ctx, GGML_TYPE_Q8_0, width, 256, 1, 1);
            auto mask = ggml_new_tensor_4d(ctx, GGML_TYPE_F16, 256, tokens, 1, 1);
            for (auto type : {GGML_TYPE_Q8_0, GGML_TYPE_Q4_0}) {
                auto v = ggml_new_tensor_4d(ctx, type, width, 256, 1, 1);
                auto op = ggml_flash_attn_ext(ctx, q, k, v, mask, 1.0f/std::sqrt(float(width)), 0, 0);
                std::printf("width=%d queries=%d V=%s GPU=%s KV bytes/head=%zu\n",
                            width, tokens, ggml_type_name(type),
                            ggml_backend_dev_supports_op(gpu, op) ? "yes" : "no",
                            ggml_nbytes(k) + ggml_nbytes(v));
            }
        }
    }
    ggml_free(ctx);
}
