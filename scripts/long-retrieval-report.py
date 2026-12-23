"""Strictly score six labelled long-context retrieval cases at each microbatch size."""
import json
import sys
import re
from pathlib import Path

root,tag=Path(sys.argv[1]),sys.argv[2]
items={r["case"]:r for r in json.loads((root/"long-retrieval-inputs.json").read_text(encoding="utf-8"))}
summary={}
for size in sys.argv[3:] or ("128","256"):
    rows=[json.loads(line) for line in (root/f"{tag}-m{size}.jsonl").read_text(encoding="utf-8").splitlines()]
    assert len(rows)==len(items) and {r["case"] for r in rows}==set(items)
    valid=exact=fields=fenced_exact=0
    cases=[]
    for row in rows:
        assert row["usage"]["prompt_tokens"]==3800 and row["usage"]["prompt_tokens_details"]["cached_tokens"]==0
        key=row["case"]
        try:
            answer=json.loads(row["output"])
            valid+=1
        except ValueError:
            answer=None
        target=items[key]["answer"]
        fence=re.fullmatch(r"```json\s*\n(.*?)\n```",row["output"].strip(),re.DOTALL)
        if fence:
            try:
                fenced_exact+=json.loads(fence.group(1))==target
            except ValueError:
                pass
        exact+=answer==target
        fields+=sum(isinstance(answer,dict) and answer.get(k)==v for k,v in target.items())
        cases.append(dict(case=key,record_start=items[key]["record_start"],target=target,
                          output=row["output"],correct=answer==target,output_tokens=row["usage"]["completion_tokens"]))
    summary[size]=dict(valid_json=valid,exact=exact,correct_fields=fields,fenced_exact=fenced_exact,cases=cases)
print(json.dumps(summary,ensure_ascii=False,indent=2))
