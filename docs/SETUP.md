# 在 Firefly 上部署和复测

[项目首页](../README.md) · [从一次推理学部署](00-从一次推理学部署.md) · [故障与复现](02-故障与复现.md)

实验环境为 AIBOX-3588S 16 GB、Debian 12 aarch64、内核 6.1.118、RKNPU 驱动 0.9.8。见[设备记录](../logs/preflight.txt)。使用板端普通用户，准备 Python 3.11、Bash、GNU Make、g++、curl、tar、sha256sum、ss 和 flock。新用户先选一条推理路线即可。

## 1. 放置仓库和权重

将完整仓库复制或克隆到板端独立目录，保留 `scripts/` 和 `fixtures/` 层级。下文示例用 `~/prj/llm-rk3588`。若已有同名部署，请使用新目录，避免覆盖在用服务。权重固定放在当前用户的 `~/models/`。两套权重合计约 9.55 GiB，下载前检查可用空间。

| 路线 | 上游与版本 | 板端位置 |
|---|---|---|
| 社区引擎 | [open_rknpu2_lm_infer v0.12.0 Linux aarch64](https://github.com/happyme531/open_rknpu2_lm_infer/releases/tag/v0.12.0) | 仓库内 `v012/bin/open_rknpu2_lm_infer` |
| 社区权重 | [happyme531 混合 W4A8 固定版本](https://huggingface.co/happyme531/Qwen3.5-4B-W4A8-Mixed-QQQ-Rot-RK3588/tree/1c568f0f49451e950ee31c1f04b39e9d0c2957d5) | `~/models/community/` 下直接放分片、MTP、索引、分词器和配置 |
| RKLLM SDK | [Rockchip rknn-llm 固定版本](https://github.com/airockchip/rknn-llm/tree/f7390530443bf84f0394255a449d7cbe81e69d1c/rkllm-runtime/Linux/librkllm_api) | 仓库根目录的 `rkllm.h` 和 `librkllmrt.so` |
| RKLLM 权重 | [Qengineering W8A8 固定版本](https://huggingface.co/Qengineering/Qwen3.5-4B-rk3588/tree/ee09c44b420e031dbe96fcb489ef30c5f3e0d1a5) | `~/models/qwen3.5-4b_w8a8_rk3588.rkllm` |

已有上述权重时可直接复用。需要下载时，可以从上表取得，或在 Windows 主机仓库根目录用 PowerShell 7.4+ 运行对应脚本。脚本使用 SSH 别名 `firefly`，先配置自己的 SSH 目标。社区脚本会向板端同名目录写入模型文件。W8A8 脚本额外在板端 `~/prj/llm-rk3588-baseline` 编译并执行早期基线，输出到主机 `results/baseline/`，需要板端空闲。

```powershell
# 社区权重
./scripts/get-community.ps1
# 可选的 W8A8 基线
./scripts/first-baseline.ps1
```

## 2. 校验并启动

以下命令在板端仓库根目录运行。[安装脚本](../scripts/install-runtime.sh)下载并校验所选运行时。若板端离线，可预先把同版社区发布包放入 `cache/engine.tgz`，或把 SDK 两个文件放入仓库根目录。若已有解压好的 `v012/`，跳过社区安装命令。已有 SDK 可直接执行 `make sdk-tools`。

**社区 MTP2**

```bash
cd ~/prj/llm-rk3588
manifest="$PWD/fixtures/community.sha256"
(cd "$HOME/models/community" && sha256sum -c "$manifest")
bash scripts/install-runtime.sh community
make smoke-mtp2
make chat-mtp2 STREAM=1 MAX_TOKENS=512
```

**RKLLM W8A8**

```bash
cd ~/prj/llm-rk3588
echo "31ebf6a003675c82c72a2893bf46136720a0ae052a40bb12814e1bf67314b8ca  $HOME/models/qwen3.5-4b_w8a8_rk3588.rkllm" | sha256sum -c -
bash scripts/install-runtime.sh rkllm
make smoke-rkllm
make chat-rkllm
```

校验失败时先核对版本。冒烟测试会询问中国首都并检查回复是否包含“北京”。其他后端为 `mtp1` 和 `mtp2-long`，分别对应单草稿和 256 行微批的双草稿。RKLLM 对话仅支持非流式。启动失败时先看 `results/<后端>-local.log`。

## 3. 可选的后台服务

先退出交互对话。部署会写入或替换当前用户的 `~/.config/systemd/user/llm-rk3588.service` 并重启该单元，四个后端共用同一服务名。服务提供本机 API，加载期间需要等待。使用 `make logs` 跟踪日志，`make enable` 或 `make disable` 控制用户服务的自动启动。

```bash
make deploy-mtp2
make status
curl --noproxy '*' http://127.0.0.1:18762/v1/models
# 结束服务后再做本地实验
make stop
```

## 4. 复测独立请求与多轮对话

测量前确保没有其他推理进程，18761–18763 端口空闲。新结果写入 `results/`。同名基准会覆写旧文件，特别是 `sweep.sh`、`matched-and-tuned.sh` 和 `confirm.py`，复跑前请移走需要保留的旧结果。

历史独立请求在性能模式测量。[performance.sh](../scripts/performance.sh) 使用 `sudo -n` 临时修改 CPU、NPU、DDR governor，退出时尝试恢复。先检查设备是否有对应 sysfs 节点、授权和散热条件。硬件采样需要只读访问 debugfs 的 NPU 负载。普通对话无需锁频。

在新板上先为 128 行配置调优，再测 512/128。下面使用未命中前缀缓存的固定输入，前三次预热，随后测十次。调优结果会保存在引擎的用户缓存中。

```bash
mkdir -p results
bash scripts/performance.sh v012/bin/open_rknpu2_lm_infer -m "$HOME/models/community" \
  tune --batches 1,2,4,128 --report results/tune.json
bash scripts/performance.sh python3 scripts/compare.py --label "repeat-$(date +%s)" \
  --length 512 --output 128 --depth 2 --ub 2 --chunk 128 --checkpoints 0 --warm 3 --reps 10
```

完整筛选需同时装好两套运行时和权重，并先运行 `make sdk-tools`。确认汇总会读取扫描产生的 ar512.jsonl，须在首次调优前执行 `bash scripts/performance.sh bash scripts/sweep.sh`。之后依次执行以下步骤。确认实验包括工单评测和多组半小时以上的连续负载，耗时较长。脚本根据当前板上的筛选结果选取候选配置。

```bash
export RKLLM_BASE_DOMAIN=3
bash scripts/performance.sh bash scripts/matched-and-tuned.sh
bash scripts/performance.sh python3 scripts/confirm.py
python3 scripts/report.py results
python3 scripts/confirm-report.py results
```

| 其他实验 | 板端命令 |
|---|---|
| 3800/128，调优 256 行并按 128、256、256、128 交错 | `bash scripts/performance.sh bash scripts/long-prefill.sh` |
| 重复长提示，允许缓存命中 | `make bench-mtp2-long WARM=1 REPS=5` |
| 单用户三轮对话，比较缓存开关 | `python3 scripts/kv_single.py` |
| 四个方案的硬件时间线 | `make profile-all` |
| 常驻开销与档案前缀复用 | `make probe-resident`、`make probe-archive` |

对话入口默认允许复用并采用引擎默认检查点。上表中允许缓存命中的测试须与独立请求分开报告。更多复算命令见[故障与复现](02-故障与复现.md)。重绘曲线需 Matplotlib，重绘硬件时间线和常驻图需 Pillow 及微软雅黑。

## 5. 数据来源

[冻结输入](../fixtures/)可直接复测。原始留出提示来自实验初始路线图、[社区引擎源文件](https://github.com/happyme531/open_rknpu2_lm_infer/blob/ebdc09671a3bce1fb19e638e9435d6188a947192/src/engine.rs)与社区模型卡。若要用 `scripts/holdout.py` 重新编码，请把同版上游源文件放入 `cache/upstream/src/engine.rs`，并保留模型目录下的 README.md。重编后可向 `compare.py` 传入 `--holdout --holdout-file results/holdout-inputs.json`。只传 `--holdout` 时使用冻结版本。

[模型清单](../logs/community-manifest.json)和 [W8A8 清单](../logs/w8-manifest.json)保留上游发布元数据。三个小型调优压缩包只存历史策略，建议按本机运行条件重新调优。
