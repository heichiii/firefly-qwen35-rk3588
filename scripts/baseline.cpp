#include <stddef.h>
#include <cstdlib>
#include <algorithm>
#include "rkllm.h"
#include <chrono>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <string>
#include <vector>

using Clock = std::chrono::steady_clock;
struct Sample {
    Clock::time_point start, first, last;
    int events = 0;
    bool error = false, smoke = false;
    RKLLMPerfStat perf{};
};

double ms(Clock::time_point start, Clock::time_point end) {
    return std::chrono::duration<double, std::milli>(end-start).count();
}

int callback(RKLLMResult *result, void *data, LLMCallState state) {
    Sample &s = *static_cast<Sample*>(data);
    if (state == RKLLM_RUN_ERROR) s.error = true;
    if (result && state == RKLLM_RUN_FINISH) s.perf = result->perf;
    if (result && (state == RKLLM_RUN_NORMAL || state == RKLLM_RUN_WAITING)) {
        auto now = Clock::now();
        if (!s.events++) s.first = now;
        s.last = now;
        if (s.smoke && result->text) std::fputs(result->text, stdout);
    }
    return 0;
}

int main(int argc, char **argv) {
    if (argc != 3 && argc != 6 && argc != 7) return 2;
    int prompt_len = argc >= 6 ? std::atoi(argv[3]) : 128;
    int output_len = argc >= 6 ? std::atoi(argv[4]) : 64;
    int repetitions = argc >= 6 ? std::atoi(argv[5]) : 13;
    if (prompt_len < 1 || prompt_len > 16000 || output_len < 1 ||
        output_len > 16384 - prompt_len || repetitions < 1) return 2;
    bool smoke = std::strcmp(argv[2], "smoke") == 0;
    auto param = rkllm_createDefaultParam();
    param.model_path = argv[1];
    param.max_context_len = argc == 3 ? 512 : std::max(4096, prompt_len + output_len);
    param.max_new_tokens = output_len;
    param.top_k = 1;
    param.ignore_eos_token = !smoke;
    param.extend_param.embed_flash = 1;
    if (const char* domain = std::getenv("RKLLM_BASE_DOMAIN"))
        param.extend_param.base_domain_id = std::atoi(domain);
    RKLLMCallback hooks{};
    hooks.result_callback = callback;
    LLMHandle handle{};
    auto init = Clock::now();
    if (rkllm_init(&handle, &param, &hooks)) return 1;
    std::printf("init_ms=%.2f\n", ms(init, Clock::now()));
    std::vector<int32_t> ids(prompt_len);
    for (int i=0; i<prompt_len; ++i) ids[i] = 1000+i;
    if (argc == 7) {
        std::ifstream tokens(argv[6]);
        for (auto &id : ids) if (!(tokens >> id)) return 2;
        int extra;
        if (tokens >> extra) return 2;
    }
    RKLLMInput input{};
    input.role = "user";
    if (smoke) {
        input.input_type = RKLLM_INPUT_PROMPT;
        input.prompt_input = "请用中文回答：中国的首都是哪座城市？";
        std::puts(input.prompt_input);
    } else {
        input.input_type = RKLLM_INPUT_TOKEN;
        input.token_input = {ids.data(), ids.size()};
    }
    RKLLMInferParam infer{};
    infer.mode = RKLLM_INFER_GENERATE;
    int status = 0;
    for (int i=0; i<(smoke ? 1 : repetitions); ++i) {
        Sample s{};
        s.smoke = smoke;
        s.start = Clock::now();
        int rc = rkllm_run(handle, &input, &infer, &s);
        auto end = Clock::now();
        std::printf("\nrow %d %d %d %.3f %d %.3f %.3f %.3f %.3f %d %.2f\n",
            i, rc, s.perf.prefill_tokens, s.perf.prefill_time_ms,
            s.perf.generate_tokens, s.perf.generate_time_ms,
            s.events ? ms(s.start,s.first) : -1., ms(s.first,s.last),
            ms(s.start,end), s.events, s.perf.memory_usage_mb);
        std::fflush(stdout);
        if (rc || s.error || !s.events) { status = 1; break; }
    }
    rkllm_destroy(handle);
    return status;
}
