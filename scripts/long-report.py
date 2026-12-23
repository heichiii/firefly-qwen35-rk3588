"""Summarize a completed, mirrored 3800/128 chunk-size experiment."""
import argparse
import json
from pathlib import Path
from statistics import median

def summarize(root, tag):
    thermal = root / f"{tag}.thermal"
    points = [[float(x) for x in line.split()] for line in thermal.read_text().splitlines()[1:] if len(line.split()) == 11]
    result = {}
    ref = None
    for index,size in enumerate((128,256,256,128)):
        label=f"{tag}-{index}-m{size}"
        data=[json.loads(line) for line in (root/(label+".jsonl")).read_text(encoding="utf-8").splitlines()]
        assert len(data)==4
        if ref is None:
            ref=data[1]["output"]
        block=[]
        for r in data[1:]:
            t=r["timings"]
            usage=r["usage"]
            assert (usage["prompt_tokens"],usage["completion_tokens"],usage["prompt_tokens_details"]["cached_tokens"])==(3800,128,0)
            start=r["unix_s"]-r["wall_ms"]/1000
            samples=[p for p in points if start<=p[0]<=start+t["ttft_ms"]/1000]
            assert samples
            block.append(dict(pp=3800000/t["prefill_ms"],decode=127000/t["decode_ms"],ttft_s=t["ttft_ms"]/1000,
                              wall_s=r["wall_ms"]/1000,temp_median_C=median(p[1] for p in samples)/1000,
                              temp_max_C=max(p[1] for p in samples)/1000,mem_min_GiB=min(p[10] for p in samples)/1048576,
                              capped_samples=sum(p[8]<2256000 or p[9]<2304000 for p in samples),sample_count=len(samples),
                              text_matches_ref=r["output"]==ref,accepted=t["spec_accepted"],proposed=t["spec_proposed"]))
        result[label]=block
    metrics=["pp","decode","ttft_s","wall_s","temp_median_C"]
    for size in (128,256):
        rows=[r for k,b in list(result.items()) if k.endswith("-m"+str(size)) for r in b]
        result[str(size)]={k:{"median":median(r[k] for r in rows),"range":[min(r[k] for r in rows),max(r[k] for r in rows)]} for k in metrics}
        result[str(size)]["identical_text"]=sum(r["text_matches_ref"] for r in rows)
    return result

if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("root",type=Path)
    p.add_argument("tag")
    args=p.parse_args()
    print(json.dumps(summarize(args.root,args.tag),indent=2))
