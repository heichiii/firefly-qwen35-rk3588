"""Compute confirmation blocks, run ranges and temperature-independent time windows."""
import json
import sys
import statistics as st
from pathlib import Path

folder=Path(sys.argv[1] if len(sys.argv) > 1 else "results")
def median_summary(xs):
    return {"median":st.median(xs),"min":min(xs),"max":max(xs),"n":len(xs)}

def read(name):
    return [json.loads(line) for line in (folder/name).read_text().splitlines()
            if line.strip()]

def tokens_per_second(r):
    return (r["usage"]["completion_tokens"]-1)*1000/r["timings"]["decode_ms"]

summary={}
for p in sorted(folder.glob("matched-w8-*.log")):
    rows = [line.split() for line in p.read_text().splitlines() if line.startswith("row ")]
    if len(rows)!=4: continue
    rows=rows[1:]
    summary[p.stem]={"decode":median_summary([(int(r[10])-1)*1000/float(r[8]) for r in rows]),
                     "prefill":median_summary([int(r[3])*1000/float(r[4]) for r in rows]),
                     "ttft_ms":median_summary([float(r[7]) for r in rows]),
                     "wall_ms":median_summary([float(r[9]) for r in rows])}
confirmation={}
for p in sorted(folder.glob("confirm-*.jsonl")):
    rows=[r for r in read(p.name) if not r["warm"]]
    key=p.stem.split("-",2)[2]
    confirmation.setdefault(key,[]).extend(rows)
reference=read("ar512.jsonl")[0]["output"]
for key,rows in confirmation.items():
    if rows:
        summary["confirmed-"+key]={"decode":median_summary([tokens_per_second(r) for r in rows]),
              "output_text_matches_ar":sum(r["output"]==reference for r in rows),
              "complete_128":sum(r["usage"]["completion_tokens"]==128 for r in rows)}
for p in sorted(folder.glob("stable-*.jsonl")):
    rows=[r for r in read(p.name) if not r["warm"]]
    if not rows: continue
    start,end=rows[0]["elapsed_s"],rows[-1]["elapsed_s"]
    first=[tokens_per_second(r) for r in rows if r["elapsed_s"]-start<=300]
    last=[tokens_per_second(r) for r in rows if end-r["elapsed_s"]<=300]
    summary[p.stem]={"measured_duration_s":end-start+rows[0]["wall_ms"]/1000,
        "first5":median_summary(first),"last5":median_summary(last),
        "overall":median_summary([tokens_per_second(r) for r in rows]),
        "full_outputs":sum(r["usage"]["completion_tokens"]==128 for r in rows)}
if (folder/"stable-w8.log").exists():
    rows=[l.split() for l in (folder/"stable-w8.log").read_text().splitlines() if l.startswith("row ")][3:]
    if rows:
        elapsed=0
        timed=[]
        for r in rows:
            elapsed+=float(r[9])/1000
            timed.append((elapsed,(int(r[10])-1)*1000/float(r[8])))
        summary["stable-w8"]={"measured_duration_s":elapsed,"first5":median_summary([v for t,v in timed if t<=300]),
            "last5":median_summary([v for t,v in timed if elapsed-t<=300]),"overall":median_summary([v for _,v in timed])}
print(json.dumps(summary,indent=2))
