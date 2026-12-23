#include <cstddef>
#include <cstdint>
#include <string>
#include <time.h>
#include "rkllm.h"

static LLMHandle handle = nullptr;
static std::string answer;
static bool failed;
static double first;

extern "C" double chat_first() { return first; }
extern "C" int chat_size() {
    int size = 0;
    return rkllm_get_kv_cache_size(handle, &size) ? -1 : size;
}
extern "C" int chat_reset() {
    return rkllm_clear_kv_cache(handle, 0, nullptr, nullptr);
}

static int collect(RKLLMResult *result, void *, LLMCallState state) {
    if (state == RKLLM_RUN_ERROR) failed = true;
    if (state == RKLLM_RUN_NORMAL && result && result->text) {
        if (!first && *result->text) {
            timespec t{};
            clock_gettime(CLOCK_MONOTONIC, &t);
            first = t.tv_sec + t.tv_nsec * 1e-9;
        }
        answer += result->text;
    }
    return 0;
}

// Only called from the single-threaded HTTP server.
extern "C" int chat_init(const char *path) {
    auto p = rkllm_createDefaultParam();
    p.model_path = path;
    p.max_context_len = 4096;
    p.max_new_tokens = 128;
    p.top_k = 1;
    p.repeat_penalty = 1;
    p.is_async = false;
    p.extend_param.embed_flash = 1;
    p.extend_param.base_domain_id = 3;
    RKLLMCallback cb{};
    cb.result_callback = collect;
    return rkllm_init(&handle, &p, &cb);
}

extern "C" const char *chat_reply(const char *prompt, int limit) {
    RKLLMInput input{};
    input.role = "user";
    input.input_type = RKLLM_INPUT_PROMPT;
    input.prompt_input = prompt;
    RKLLMInferParam gen{};
    gen.mode = RKLLM_INFER_GENERATE;
    gen.max_new_tokens = limit;
    gen.keep_history = 1;
    first = 0;
    answer.clear();
    failed = false;
    if (rkllm_run(handle, &input, &gen, &answer) || failed) return nullptr;
    return answer.c_str();
}

extern "C" void chat_close() {
    rkllm_destroy(handle);
}
