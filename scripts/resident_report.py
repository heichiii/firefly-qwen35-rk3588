"""Summarize resident_probe.py folders. Uses Python 3.9+ stdlib."""
import csv
import json
import re
import sys
from pathlib import Path
from statistics import mean, median


def read(path):
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def score(answer, expected):
    if expected is None:
        return None
    if isinstance(expected, str):
        return answer == expected
    try:
        return json.loads(answer) == expected
    except ValueError:
        return False


def summarize(root, backend):
    raw = read(root/(backend+".jsonl"))
    samples = read(root/(backend+".samples"))
    log = (root/(backend+".log")).read_text(encoding="utf-8")
    logged = [json.loads(t) for t in re.findall(r'timings=(\{.*?\})(?=\s|$)',log)]
    assert logged == [r["timings"] for r in raw], "timing log out of sync"
    assert samples[0]["t"] < raw[0]["start"] and raw[-1]["end"] < samples[-1]["t"]
    assert all(0<b["t"]-a["t"]<.5 for a,b in zip(samples,samples[1:]))
    print(backend,len(samples),"samples, peak SoC",max(p["temp"]["soc-thermal"] for p in samples))
    for row in raw:
        timing,usage = row["timings"],row["usage"]
        points = [p for p in samples if row["start"]<=p["t"]<row["end"]]
        assert points and timing["ttft_ms"]<row["seconds"]*1000
        yield dict(backend=backend,task=row["task"],start_s=row["start"],end_s=row["end"],
                   input=usage["prompt_tokens"],cached=usage["prompt_tokens_details"]["cached_tokens"],
                   common=timing["common_prefix_tokens"],output=usage["completion_tokens"],
                   prepare_s=timing["prepare_ms"]/1000,prefill_s=timing["prefill_ms"]/1000,
                   ttft_s=timing["ttft_ms"]/1000,decode_s=timing["decode_ms"]/1000,wall_s=row["seconds"],
                   exact=score(row["answer"],row["expected"]),samples=len(points),
                   cpu_pct=mean(p["cpu"][0] for p in points),npu_pct=mean(mean(p["npu"]) for p in points),
                   dmc_pct=mean(p["ddr"] for p in points),ddr_mhz=mean(p["ddr_mhz"] for p in points),
                   soc_peak_C=max(p["temp"]["soc-thermal"] for p in points))


def aggregate(rows):
    result = dict(n=len(rows),exact=sum(r["exact"] is True for r in rows),
                  total_s=sum(r["wall_s"] for r in rows))
    for key in ("input","cached","output","ttft_s","wall_s","prepare_s","prefill_s","decode_s"):
        result[key+"_median"] = median(r[key] for r in rows)
    return result


def report(root):
    archive = root.name.startswith("archive-")
    names = ["mtp2"] if archive else ["mtp2-long","mtp2"]
    rows = [r for b in names for r in summarize(root,b)]
    with (root/"requests.csv").open("w",encoding="utf-8-sig",newline="") as out:
        writer = csv.DictWriter(out,fieldnames=rows[0])
        writer.writeheader()
        writer.writerows(rows)
    stats = {}
    if archive:
        assert len(rows)==19
        raw = read(root/"mtp2.jsonl")
        for a,b in [(1,5),(13,9)]:
            for i in range(4):
                left,right = raw[a+i],raw[b+i]
                assert left["expected"] == right["expected"]
                lines = left["prompt"].splitlines()
                assert right["prompt"].splitlines()==lines[1:-1]+[lines[0],lines[-1]]
        for arm in "AB":
            group = [r for r in rows if r["task"].startswith(arm)]
            assert len(group)==8
            stats[arm] = aggregate(group)
            stats[arm+"_first"] = aggregate(group[::4])
            stats[arm+"_next"] = aggregate([r for r in group if not r["task"].endswith("-0")])
        for task in ["old","edited"]:
            stats[task] = rows[-2 if task=="old" else -1]["exact"]
        for scope in ["","_next"]:
            a,b = stats["A"+scope],stats["B"+scope]
            print("Reduction",scope,1-b["total_s"]/a["total_s"])
    else:
        for name in names:
            data = {r["task"]:r for r in rows if r["backend"]==name}
            assert len(data)==15
            raw = {r["task"]:r for r in read(root/(name+".jsonl"))}
            assert raw["first"]["prompt"]==raw["return"]["prompt"]==raw["repeat"]["prompt"]
            stats[name] = {"same_output":len({raw[t]["answer"] for t in ("first","return","repeat")})==1}
            for tag in ("before","between","after"):
                stats[name][tag]=aggregate([r for t,r in data.items() if t.startswith(tag)])
            for task in ("first","resident1","resident2","return","repeat"):
                r=data[task]
                print(name,task,*(round(r[k],3) for k in ("input","cached","prepare_s","ttft_s","wall_s")))
    (root/"summary.json").write_text(json.dumps(stats,indent=2),encoding="utf-8")
    for k,v in stats.items():
        if archive:
            print(k,v)
        else:
            print(k,v["same_output"],[(v[t]["exact"],round(v[t]["total_s"],3)) for t in ("before","between","after")])


if __name__=="__main__":
    for folder in sys.argv[1:]:
        report(Path(folder))
