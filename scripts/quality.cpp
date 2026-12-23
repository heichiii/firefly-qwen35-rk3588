#include <cstdlib>
#include <cstddef>
#include "rkllm.h"
#include <cstdio>
#include <fstream>
#include <iostream>
#include <string>

struct Reply {
    std::string text;
    bool failed = false;
};

int collect(RKLLMResult *result, void *data, LLMCallState state) {
    auto &reply = *static_cast<Reply *>(data);
    if (state == RKLLM_RUN_ERROR) reply.failed = true;
    if (state == RKLLM_RUN_NORMAL && result && result->text) reply.text += result->text;
    return 0;
}

int main(int argc, char **argv) {
    if (argc != 3) return 2;
    auto p = rkllm_createDefaultParam();
    p.model_path = argv[1];
    p.max_context_len = 4096;
    p.max_new_tokens = 128;
    p.top_k = 1;
    p.repeat_penalty = 1;
    p.extend_param.embed_flash = 1;
    if (const char* domain = std::getenv("RKLLM_BASE_DOMAIN"))
        p.extend_param.base_domain_id = std::atoi(domain);
    RKLLMCallback cb{};
    cb.result_callback = collect;
    LLMHandle h{};
    if (rkllm_init(&h, &p, &cb)) return 1;
    std::ifstream input(argv[2]);
    if (!input) return 2;
    std::string line;
    int i = 0;
    while (std::getline(input,line)) {
        RKLLMInput req{};
        req.role = "user";
        req.input_type = RKLLM_INPUT_PROMPT;
        req.prompt_input = line.c_str();
        RKLLMInferParam gen{};
        gen.mode = RKLLM_INFER_GENERATE;
        Reply reply;
        if (rkllm_run(h,&req,&gen,&reply) || reply.failed) return 1;
        std::ofstream out("results/w8-ticket-"+std::to_string(i++)+".txt");
        out << reply.text;
        if (!out) return 1;
    }
    return rkllm_destroy(h);
}
