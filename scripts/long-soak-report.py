import json
import sys
from pathlib import Path
from statistics import median

root,tag=Path(sys.argv[1]),sys.argv[2]
points=[[float(v) for v in line.split()] for line in (root/(tag+".thermal")).read_text().splitlines()[1:] if len(line.split())==11]
summary={}
for size in (256,128):
    rows=[json.loads(l) for l in (root/f"{tag}-m{size}.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows)==13
    per_request=[]
    for r in rows:
        t=r["timings"]
        u=r["usage"]
        assert (u["prompt_tokens"],u["completion_tokens"],u["prompt_tokens_details"]["cached_tokens"])==(3800,128,0)
        begin=r["unix_s"]-r["wall_ms"]/1000
        p=[v for v in points if begin<=v[0]<=begin+t["ttft_ms"]/1000]
        assert p
        per_request.append(dict(iteration=r["iteration"],pp=3800000/t["prefill_ms"],decode=127000/t["decode_ms"],
                                ttft_s=t["ttft_ms"]/1000,wall_s=r["wall_ms"]/1000,
                                temp_C=median(v[1]/1000 for v in p),peak_C=max(v[1]/1000 for v in p),
                                cap_fraction=sum(v[8]<2256000 or v[9]<2304000 for v in p)/len(p),
                                min_available_GiB=min(v[10]/1048576 for v in p)))
    groups={"first_3_measured":per_request[3:6],"last_3_measured":per_request[-3:],"all_measured":per_request[3:]}
    result={k:{key:median(row[key] for row in group) for key in ("pp","decode","ttft_s","wall_s","temp_C","cap_fraction")} for k,group in groups.items()}
    result["rows"]=per_request
    summary[size]=result
print(json.dumps(summary,indent=2))
