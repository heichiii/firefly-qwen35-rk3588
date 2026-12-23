"""Summarize measured resident requests and strictly score the frozen ticket test."""
import json
import sys
import statistics
from pathlib import Path

results = Path(sys.argv[1] if len(sys.argv) > 1 else "results")
tickets = json.loads(Path("fixtures/tickets-test.json").read_text())

def score(outputs):
    exact = valid = fields = 0
    failures = []
    for i,(item,text) in enumerate(zip(tickets,outputs,strict=True)):
        try:
            parsed = json.loads(text)
            valid += 1
        except (ValueError,TypeError):
            parsed = None
        expected = item["answer"]
        exact += parsed == expected
        if isinstance(parsed,dict):
            fields += sum(parsed.get(k)==v for k,v in expected.items())
        if parsed != expected:
            failures.append(i)
    return dict(records=len(outputs),valid_json=valid,exact=exact,fields=fields,failures=failures)

summary = {}
for path in sorted(results.glob("*.jsonl")):
    rows = [json.loads(line) for line in path.read_text().splitlines()]
    if rows and "warm" not in rows[0]:
        continue
    if "ticket" in path.stem:
        if len(rows)==len(tickets):
            summary[path.stem]=score([r["output"] for r in rows])
        continue
    rows = [r for r in rows if not r["warm"]]
    if not rows:
        continue
    samples = {}
    for r in rows:
        t=r["timings"]
        n=r["usage"]["completion_tokens"]
        for key,v in dict(prefill=r["usage"]["prompt_tokens"]*1000/t["prefill_ms"],
                          decode=(n-1)*1000/t["decode_ms"],ttft_ms=t["ttft_ms"],
                          wall_ms=r["wall_ms"], output_tokens=n, proposed=t["spec_proposed"],
                          accepted=t["spec_accepted"]).items():
            samples.setdefault(key,[]).append(v)
    summary[path.stem]={k:[round(f(v),4) for f in (min,statistics.median,max)]
                        for k,v in samples.items()}
    summary[path.stem]["n"]=len(rows)
if (results/"w8-ticket-99.txt").exists():
    summary["w8-tickets"]=score([(results/f"w8-ticket-{i}.txt").read_text() for i in range(100)])
print(json.dumps(summary,indent=2))
