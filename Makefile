# Run GNU Make from the repository root on Firefly.
.NOTPARALLEL:
BACKENDS := rkllm mtp1 mtp2 mtp2-long
WARM ?= 1
REPS ?= 5
SMOKE := $(addprefix smoke-,$(BACKENDS))
CHAT := $(addprefix chat-,$(BACKENDS))
DEPLOY := $(addprefix deploy-,$(BACKENDS))
.PHONY: help smoke-all $(SMOKE) $(CHAT) $(DEPLOY) bench-mtp2-long compare-multiturn profile-all probe-resident probe-archive stop status logs enable disable
SRC := scripts
SDK := .
RUN := python3 $(SRC)/runner.py
UNIT := llm-rk3588.service

help:
	@echo "                RKLLM W8A8     Community MTP1   MTP2 (128)    MTP2 Long (256)"
	@echo "Smoke           smoke-rkllm    smoke-mtp1       smoke-mtp2    smoke-mtp2-long"
	@echo "Terminal chat   chat-rkllm     chat-mtp1        chat-mtp2     chat-mtp2-long"
	@echo "Streaming       make chat-mtp2 STREAM=1 MAX_TOKENS=1024 (default 512, /max to change)"
	@echo "Background API  deploy-rkllm   deploy-mtp1      deploy-mtp2   deploy-mtp2-long"
	@echo "make bench-mtp2-long WARM=1 REPS=5   (3800 input, cached repeats, up to 128 output)"
	@echo "make profile-all   (4 cached conversations with board telemetry)"
	@echo "make probe-resident | probe-archive   (MTP2 KV reuse experiments)"
	@echo "make smoke-all (4 profiles) | make compare-multiturn (3 original baselines)"
	@echo "make status | logs | stop | enable | disable"
	@echo "One background API at 127.0.0.1:18762. Stop before local tests."
	@echo "make sdk-tools (build RKLLM benchmark, quality and chat tools)"
	@echo "Chat commands: /reset /exit"

smoke-all: $(SMOKE)
smoke-rkllm chat-rkllm deploy-rkllm compare-multiturn: librk_chat.so

.PHONY: sdk-tools
sdk-tools: baseline-matched quality librk_chat.so

baseline-matched: $(SRC)/baseline.cpp
quality: $(SRC)/quality.cpp
baseline-matched quality: $(SDK)/rkllm.h $(SDK)/librkllmrt.so
	$(CXX) -std=c++11 -O2 -I$(SDK) $(filter %.cpp,$^) -L$(SDK) -lrkllmrt -o $@

librk_chat.so: $(SRC)/rk_chat.cpp $(SDK)/rkllm.h $(SDK)/librkllmrt.so
	$(CXX) -std=c++11 -O2 -shared -fPIC -I$(SDK) $< -L$(SDK) -lrkllmrt -Wl,-rpath,'$$ORIGIN' -o $@.tmp
	mv $@.tmp $@

$(SMOKE): smoke-%:
	$(RUN) smoke $*

$(CHAT): chat-%:
ifeq ($(STREAM),1)
	@if [ "$*" = rkllm ]; then echo "RKLLM chat only supports non-streaming mode."; exit 1; fi
	python3 $(SRC)/stream_chat.py --backend $* --max-tokens "$${MAX_TOKENS:-512}"
else
	$(RUN) chat $*
endif

$(DEPLOY): deploy-%:
	$(RUN) deploy $*

bench-mtp2-long: results/prompts.json
	@if ss -Hltn 'sport = :18761 or sport = :18762 or sport = :18763' | grep -q .; then echo "Stop the running chat or service before benchmarking."; exit 1; fi
	NO_PROXY=127.0.0.1,localhost no_proxy=127.0.0.1,localhost \
	flock -n results/.local-model.lock bash $(SRC)/performance.sh python3 $(SRC)/compare.py \
		--label "mtp2-long-$$(date +%Y%m%d-%H%M%S)" --length 3800 --output 128 \
		--depth 2 --ub 2 --chunk 256 --cache-prompt --warm $(WARM) --reps $(REPS)

profile-all: librk_chat.so
	python3 $(SRC)/profile_board.py

probe-resident probe-archive: probe-%:
	python3 $(SRC)/resident_probe.py $*

results/prompts.json:
	mkdir -p results
	cp fixtures/prompts.json $@

compare-multiturn:
	$(RUN) compare

stop status enable disable:
	systemctl --user $@ $(UNIT)

logs:
	journalctl --user -u $(UNIT) -f
