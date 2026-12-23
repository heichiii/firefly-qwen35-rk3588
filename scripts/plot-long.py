"""Plot long-prompt throughput and measured temperatures for each sustained run."""
import argparse
import json
from pathlib import Path
from statistics import median
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

p=argparse.ArgumentParser()
p.add_argument("soak")
p.add_argument("bucket")
args=p.parse_args()
logs=Path("logs/results")
fig,axs=plt.subplots(2,1,sharex=True,figsize=(8,5.7),layout="constrained")
out={}
for size,tag in [(128,args.soak),(192,args.bucket),(256,args.soak)]:
    name=tag if size==192 else f"{tag}-m{size}"
    rows=[json.loads(l) for l in (logs/(name+".jsonl")).read_text(encoding="utf-8").splitlines()]
    assert len(rows)==13
    points=[[float(v) for v in l.split()] for l in (logs/(tag+".thermal")).read_text().splitlines()[1:] if len(l.split())==11]
    data=[]
    for r in rows:
        usage=r["usage"]
        assert (usage["prompt_tokens"],usage["completion_tokens"],usage["prompt_tokens_details"]["cached_tokens"])==(3800,128,0)
        t=r["timings"]
        begin=r["unix_s"]-r["wall_ms"]/1000
        pre=[s for s in points if begin<=s[0]<=begin+t["ttft_ms"]/1000]
        data.append(dict(pp=3800000/t["prefill_ms"],decode=127000/t["decode_ms"],ttft_s=t["ttft_ms"]/1000,
                         wall_s=r["wall_ms"]/1000,temp_C=median(s[1]/1000 for s in pre),
                         capped_fraction=sum(s[8]<2256000 or s[9]<2304000 for s in pre)/len(pre)))
    out[size]={}
    for k,d in [("all",data[3:]),("first3",data[3:6]),("last3",data[-3:])]:
        out[size][k]={m:median(r[m] for r in d) for m in d[0]}
    for idx,m in enumerate(("pp","temp_C")):
        axs[idx].plot(range(1,14),[r[m] for r in data],marker="o",ms=3,label=f"{size} tokens")
for a in axs:
    a.axvspan(.8,3.5,color="#888",alpha=.10)
    a.spines[["top","right"]].set_visible(False)
    a.grid(axis="y",alpha=.2)
axs[0].axhline(171.25,ls="--",lw=1,color="#694f40",label="Published (different input)")
axs[0].set(ylabel="Prefill (tokens/s)",title="Qwen3.5-4B on RK3588S   |   3,800 input, 128 output")
axs[0].legend(fontsize=8,ncol=2)
axs[1].set(ylabel="Median SoC temperature (°C)",xlabel="Consecutive request (1–3 warm-up)",xticks=range(1,14))
Path("results").mkdir(exist_ok=True)
fig.savefig("results/long-prefill.png",dpi=170)
print(json.dumps(out,indent=2))
