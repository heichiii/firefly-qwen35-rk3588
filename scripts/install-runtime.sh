#!/bin/bash
# Install one pinned runtime on the board. Models are stored separately.
set -euo pipefail
cd "$(dirname "$0")/.."
fetch() {
    local dest=$1 digest=$2 url=$3
    if [[ -e "$dest" ]]; then
        printf '%s  %s\n' "$digest" "$dest" | sha256sum -c -
        return
    fi
    curl -fL --retry 3 -o "$dest.part" "$url"
    printf '%s  %s\n' "$digest" "$dest.part" | sha256sum -c -
    mv "$dest.part" "$dest"
}
case "${1:-}" in
    community)
        if [[ -e v012 ]]; then
            echo "v012 already exists. Keeping the existing installation." >&2
            exit 1
        fi
        mkdir -p cache
        fetch cache/engine.tgz 995fbeec056b91e34d0c6d085bbfd7c9722459954f9fcd68f8cbd84811422ad9 \
          https://github.com/happyme531/open_rknpu2_lm_infer/releases/download/v0.12.0/open_rknpu2_lm_infer-v0.12.0-linux-aarch64.tar.gz
        dest=$(mktemp -d cache/v012.XXXXXXXX)
        tar -xzf cache/engine.tgz --strip-components=1 -C "$dest"
        test -x "$dest/bin/open_rknpu2_lm_infer"
        mv -T "$dest" v012
        ;;
    rkllm)
        sdk=https://raw.githubusercontent.com/airockchip/rknn-llm/f7390530443bf84f0394255a449d7cbe81e69d1c/rkllm-runtime/Linux/librkllm_api
        fetch rkllm.h 4ad19442de58df1b7d1ed0884ed75b8d4b5107cc4e75b7e44900b1f95a32c57c "$sdk/include/rkllm.h"
        fetch librkllmrt.so f25e9b099db08aaacd0a3ac62b4697d3951d6ae61ae41ea09f6702cfa89eb32c "$sdk/aarch64/librkllmrt.so"
        make sdk-tools
        ;;
    *) echo "Usage: bash scripts/install-runtime.sh community|rkllm" >&2; exit 2 ;;
esac
