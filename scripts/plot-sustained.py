"""Plot individual warm measurements and match board temperatures by Unix time."""
import json
import re
import statistics as st
from datetime import datetime
from pathlib import Path
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

root = Path("logs/results")
out = Path("results")
out.mkdir(exist_ok=True)
def records(pattern):
    return [r for path in sorted(root.glob(pattern)) for line in path.read_text(encoding="utf-8").splitlines() if (r:=json.loads(line)) and not r["warm"]]
def speed(r):
    return 1000*(r["usage"]["completion_tokens"]-1)/r["timings"]["decode_ms"]
board=[]
for line in Path("logs/iteration-telemetry.txt").read_text(encoding="utf-8-sig").splitlines():
    m=re.match(r"(\S+) (\d+) (\d+) (\d+) (\d+) (\d+) (\d+) NPU load:",line)
    if m:
        board.append((datetime.fromisoformat(m[1].replace(",",".")).timestamp(),int(m[2])/1000))
fig, axes=plt.subplots(2,1,figsize=(8.2,5.8),sharex=True,layout="constrained")
stats={}
for tag,label,color in [("baseline","Tuned MTP1, two microbatches","#555B71"),("candidate","MTP2, two microbatches, checkpoints off","#00796B")]:
    rows=records(f"stable-{tag}.jsonl")
    origin=rows[0]["unix_s"]-rows[0]["wall_ms"]/1000
    temp=[(ts,t) for ts,t in board if origin<=ts<=rows[-1]["unix_s"]]
    axes[0].plot([(r["unix_s"]-origin)/60 for r in rows],[speed(r) for r in rows],label=label,color=color,lw=1.3)
    axes[1].plot([(ts-origin)/60 for ts,_ in temp],[t for _,t in temp],color=color,lw=.9)
    stats[tag]={"temperature_peak_C":max(t for _,t in temp),"temperature_median_C":st.median(t for _,t in temp),"temperature_samples":len(temp)}
for key in ("no-checkpoints","tuned-dual"):
    rows=records(f"confirm-*-{key}.jsonl")
    stats[key]={k:st.median(v) for k,v in {
        "decode_tok_s":[speed(r) for r in rows],"prefill_tok_s":[512000/r["timings"]["prefill_ms"] for r in rows],
        "ttft_ms":[r["timings"]["ttft_ms"] for r in rows],"wall_ms":[r["wall_ms"] for r in rows]}.items()}
axes[0].axhline(11.471,color="#AB5B17",ls="--",lw=1,label="Published 11.471 (different prompt)")
axes[0].set(ylabel="Decode (tokens/s)",title="Qwen3.5-4B on Firefly RK3588S  |  512 input, 128 output")
axes[1].set(xlabel="Minutes after warm-up",ylabel="SoC temperature (°C)")
axes[0].legend(fontsize=9,loc="center right")
for ax in axes:
    ax.grid(axis="y",alpha=.2)
    ax.spines[["top","right"]].set_visible(False)
fig.savefig(out/"sustained.png",dpi=170)
(out/"paired-metrics.json").write_text(json.dumps(stats,indent=2))
