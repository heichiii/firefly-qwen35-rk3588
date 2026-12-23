# Run from the project root with PowerShell 7.
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$ProgressPreference = 'SilentlyContinue'
$repo = 'https://raw.githubusercontent.com/airockchip/rknn-llm/f7390530443bf84f0394255a449d7cbe81e69d1c'
$model = 'qwen3.5-4b_w8a8_rk3588.rkllm'
$sha = '31ebf6a003675c82c72a2893bf46136720a0ae052a40bb12814e1bf67314b8ca'
$uri = "https://huggingface.co/Qengineering/Qwen3.5-4B-rk3588/resolve/ee09c44b420e031dbe96fcb489ef30c5f3e0d1a5/${model}?download=true"
New-Item -ItemType Directory -Force cache,results/baseline | Out-Null
if (!(Test-Path cache/model.rkllm) -or (Get-Item cache/model.rkllm).Length -ne 5578247044) {
    Invoke-WebRequest $uri -OutFile cache/model.rkllm -Resume
}
if ((Get-FileHash cache/model.rkllm).Hash -ne $sha) { throw 'Host weight checksum mismatch' }
foreach ($path in 'aarch64/librkllmrt.so','include/rkllm.h') {
    Invoke-WebRequest "$repo/rkllm-runtime/Linux/librkllm_api/$path" -OutFile "cache/$(Split-Path $path -Leaf)"
}
$dir = 'prj/llm-rk3588-baseline'
ssh firefly "mkdir -p $dir models"
scp scripts/preflight.sh scripts/baseline.cpp scripts/run.sh cache/rkllm.h cache/librkllmrt.so "firefly:${dir}/"
ssh firefly "cd $dir && sh preflight.sh" >results/baseline/preflight-run.txt
ssh firefly "cd $dir && g++ -O2 baseline.cpp -L. -lrkllmrt -o baseline"
$existing = ssh firefly "test ! -e models/$model || echo exists"
if (!$existing) {
    scp cache/model.rkllm "firefly:models/$model.part"
    ssh firefly "cd models && echo '$sha  $model.part' | sha256sum -c - && mv $model.part $model"
} else {
    ssh firefly "cd models && echo '$sha  $model' | sha256sum -c -"
}
foreach ($mode in 'smoke','bench') {
    ssh firefly "cd $dir && sh run.sh $mode 2>&1" | Tee-Object "results/baseline/$mode.txt"
    scp "firefly:${dir}/$mode.telemetry" results/baseline/
}
