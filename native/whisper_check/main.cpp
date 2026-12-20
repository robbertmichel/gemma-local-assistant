// Project-owned bridge to the pinned whisper.cpp C API. File input only.
#include "whisper.h"
#include <algorithm>
#include <cmath>
#include <chrono>
#include <fstream>
#include <iomanip>
#include <iostream>
#include <memory>
#include <stdexcept>
#include <string>
#include <sys/resource.h>
#include <vector>

#ifdef GEMMA_WHISPER_SMALL
static constexpr bool small = true;
static constexpr const char *model_name = "small";
#else
static constexpr bool small = false;
static constexpr const char *model_name = "base";
#endif

static double milliseconds() {
    return std::chrono::duration<double, std::milli>(
        std::chrono::steady_clock::now().time_since_epoch()).count();
}

static void json_text(const std::string &text) {
    std::cout << '"';
    for (unsigned char ch : text) {
        if (ch == '"' || ch == '\\') std::cout << '\\' << ch;
        else if (ch < 32) std::cout << "\\u" << std::hex << std::setw(4)
                                   << std::setfill('0') << int(ch) << std::dec;
        else std::cout << ch;
    }
    std::cout << '"';
}

static void number(double value) {
    if (std::isfinite(value)) std::cout << value;
    else std::cout << "null";
}

static std::vector<float> read_pcm(const char *path) {
    std::ifstream file(path, std::ios::binary | std::ios::ate);
    const auto bytes = file.tellg();
    if (!file || bytes <= 0 || bytes % 4 != 0 || bytes > 16000LL * 600 * 4)
        throw std::runtime_error("Expected nonempty 16 kHz float32 PCM, at most ten minutes");
    std::vector<float> audio(static_cast<size_t>(bytes) / 4);
    file.seekg(0);
    file.read(reinterpret_cast<char *>(audio.data()), bytes);
    if (!file) throw std::runtime_error("PCM input could not be read");
    for (float sample : audio)
        if (!std::isfinite(sample)) throw std::runtime_error("PCM contains nonfinite samples");
    return audio;
}

static void transcribe(const char *weights, const char *path, const char *language, bool wake) {
    if (!(small && std::string(language) == "auto") && whisper_lang_id(language) < 0)
        throw std::runtime_error("Unsupported Whisper language");
    const auto audio = read_pcm(path);
    if (std::all_of(audio.begin(), audio.end(), [](float value) { return value == 0; })) {
        rusage usage{};
        getrusage(RUSAGE_SELF, &usage);
        std::cout << "{\"model\":\"" << model_name << "\",\"segments\":[],\"peak_rss_bytes\":" << usage.ru_maxrss << "}\n";
        return;
    }
    auto options = whisper_context_default_params();
    options.use_gpu = false;
    options.flash_attn = true;
    const double loading = milliseconds();
    std::unique_ptr<whisper_context, decltype(&whisper_free)> context(
        whisper_init_from_file_with_params(weights, options), whisper_free);
    if (!context) throw std::runtime_error("Whisper model could not load");
    auto *ctx = context.get();
    if (!whisper_is_multilingual(ctx) || whisper_model_n_audio_layer(ctx) != (small ? 12 : 6))
        throw std::runtime_error("Incorrect multilingual model for this helper");
    const double loaded = milliseconds();
    auto params = whisper_full_default_params(WHISPER_SAMPLING_GREEDY);
    params.n_threads = small ? 4 : 2;
    params.no_context = true;
    params.n_max_text_ctx = 0;
    params.language = language;
    if (small && wake) params.initial_prompt = "Hey Gemma. Bye Gemma.";
    params.temperature = 0;
    params.temperature_inc = 0;
    params.greedy.best_of = 1;
    params.suppress_nst = true;
    params.print_realtime = false;
    params.print_progress = false;
    params.print_timestamps = false;
    if (whisper_full(ctx, params, audio.data(), static_cast<int>(audio.size())) != 0)
        throw std::runtime_error("Whisper decoding failed");
    const double decoded = milliseconds();
    std::cout << "{\"model\":\"" << model_name << "\",\"segments\":[";
    // Segment confidence is emitted below, rather than discarded as in CLI JSON.
    const int count = whisper_full_n_segments(ctx);
    for (int i = 0; i < count; ++i) {
        if (i) std::cout << ',';
        double logprob = 0;
        int tokens = 0;
        for (int j = 0; j < whisper_full_n_tokens(ctx, i); ++j) {
            const auto token = whisper_full_get_token_data(ctx, i, j);
            if (token.id < whisper_token_eot(ctx)) { logprob += token.plog; ++tokens; }
        }
        std::cout << "{\"text\":";
        json_text(whisper_full_get_segment_text(ctx, i));
        std::cout << ",\"no_speech_prob\":";
        number(whisper_full_get_segment_no_speech_prob(ctx, i));
        std::cout << ",\"avg_text_logprob\":";
        if (tokens) number(logprob / tokens); else std::cout << "null";
        std::cout << '}';
    }
    rusage usage{};
    getrusage(RUSAGE_SELF, &usage);
    std::cout << "],\"peak_rss_bytes\":" << usage.ru_maxrss
              << ",\"model_load_ms\":" << loaded - loading
              << ",\"decode_ms\":" << decoded - loaded << "}\n";
}

int main(int argc, char **argv) {
    try {
        if (argc != (small ? 5 : 4))
            throw std::runtime_error("Supply model, PCM file, language and (small only) dictation/wake mode");
        if (small && std::string(argv[4]) != "wake" && std::string(argv[4]) != "dictation")
            throw std::runtime_error("Small mode must be dictation or wake");
        transcribe(argv[1], argv[2], argv[3], small && std::string(argv[4]) == "wake");
        return 0;
    } catch (const std::exception &error) {
        std::cerr << error.what() << '\n';
        return 1;
    }
}
