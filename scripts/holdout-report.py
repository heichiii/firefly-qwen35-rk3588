"""Per-prompt comparison on additional inputs frozen before their first measurement."""
import json
import statistics as st
from pathlib import Path

root=Path("logs/results")
def load(name):
    records=[json.loads(line) for line in (root/f"holdout-{name}.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(records)==9
    return [r for r in records if not r["warm"]]

def stats(rows):
    assert len(rows)==2 and all(r["usage"]["prompt_tokens"]==512 for r in rows)
    output=[r["usage"]["completion_tokens"] for r in rows]
    return {"output_tokens":output,
            "decode_tok_s":st.median((n-1)*1000/r["timings"]["decode_ms"] for n,r in zip(output,rows)),
            "prefill_tok_s":st.median(512000/r["timings"]["prefill_ms"] for r in rows),
            "ttft_ms":st.median(r["timings"]["ttft_ms"] for r in rows),
            "wall_ms":st.median(r["wall_ms"] for r in rows),
            "accepted_proposed":[[r["timings"]["spec_accepted"],r["timings"]["spec_proposed"]] for r in rows]}
a,b=load("mtp1"),load("mtp2")
report={}
for case in dict.fromkeys(r["case"] for r in a):
    x=[r for r in a if r["case"]==case]
    y=[r for r in b if r["case"]==case]
    base,candidate=stats(x),stats(y)
    report[case]={"baseline":base,"candidate":candidate,"same_output_text":all(r["output"]==s["output"] for r,s in zip(x,y)),
                  "decode_change_pct":100*(candidate["decode_tok_s"]/base["decode_tok_s"]-1),
                  "wall_change_pct":100*(candidate["wall_ms"]/base["wall_ms"]-1)}
print(json.dumps(report,indent=2))
