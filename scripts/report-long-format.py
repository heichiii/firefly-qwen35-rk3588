"""Report raw JSON and fenced JSON separately without modifying saved responses."""
import json
import re
import statistics
import sys
from pathlib import Path

root=Path(sys.argv[1])
report={}
pairs = {"control":("lx-control-inputs.json","lx-new-control.jsonl"),
         "format":("lx-format-inputs.json","lx-new-format.jsonl")}
if "--original" in sys.argv[2:]:
    pairs = {"control":("long-retrieval-inputs.json","retrieval-1796095587-m256.jsonl"),
             "format":("original-format-inputs.json","original-format-m256.jsonl")}
for arm,(inputs,outputs) in pairs.items():
    cases={r["case"]:r for r in json.loads((root/inputs).read_text(encoding="utf-8"))}
    lines=(root/outputs).read_text(encoding="utf-8").splitlines()
    rows=[json.loads(line) for line in lines]
    assert len(rows)==len(cases)==len({r["case"] for r in rows})
    raw=wrapped=valid=fields=0
    detail=[]
    for r in rows:
        item=cases[r["case"]]
        assert r["usage"]["prompt_tokens"]==len(item["ids"])
        assert r["usage"]["prompt_tokens_details"]["cached_tokens"]==0
        text=r["output"].strip()
        matched=re.fullmatch(r"```json\s*\n(.*?)\n```",text,re.DOTALL)
        try:
            a=json.loads(text)
            valid+=1
        except ValueError:
            a=None
        raw+=a==item["answer"]
        fields+=sum(isinstance(a,dict) and a.get(k)==v for k,v in item["answer"].items())
        if matched:
            try:
                wrapped+=json.loads(matched.group(1))==item["answer"]
            except ValueError:
                pass
        detail.append({"case":r["case"],"expected":item["answer"],"output":r["output"],
                       "input":len(item["ids"]),"tokens":r["usage"]["completion_tokens"],"strict":a==item["answer"]})
    report[arm]=dict(total=len(rows),valid_json=valid,exact=raw,strict_fields=fields,fenced_exact=wrapped,
                     median_output_tokens=statistics.median(r["tokens"] for r in detail),cases=detail)
print(json.dumps(report,ensure_ascii=False,indent=2))
