"""Confirm the fastest screened 512/128 configuration against tuned MTP1."""
import json
from pathlib import Path
from statistics import median
import subprocess

root = Path("results")
def measured(label):
    return [r for r in map(json.loads,(root/(label+".jsonl")).read_text().splitlines())
            if not r["warm"]]
def speed(label):
    rows = measured(label)
    if len(rows)<3 or any(r["usage"]["completion_tokens"]!=128 for r in rows):
        raise RuntimeError("Incomplete benchmark "+label)
    return median(127000/r["timings"]["decode_ms"] for r in rows)

families = {"tuned-ar":(0,1), "tuned-dual":(1,2),"tuned-k2":(2,2),"tuned-k3":(3,2)}
parent = max(families,key=speed)
depth, ub = families[parent]
subprocess.run(["python3","scripts/compare.py","--label","no-checkpoints","--depth",str(depth),
                "--ub",str(ub),"--checkpoints","0"],check=True)
families["no-checkpoints"]=(depth,ub)
winner = max(families,key=speed)
(root/"selection.json").write_text(json.dumps({"speeds":{k:speed(k) for k in families},
                                               "candidate":winner},indent=2))
def run(label, family, *options):
    depth, ub = families[family]
    if family=="no-checkpoints":
        options=("--checkpoints","0",*options)
    subprocess.run(["python3","scripts/compare.py","--label",label,"--depth",str(depth),"--ub",str(ub),*options],check=True)

# Reverse the block order on the second pass.
for i,family in enumerate(["tuned-dual",winner,winner,"tuned-dual"]):
    run(f"confirm-{i}-{family}",family,"--warm","1","--reps","5")
run("long-candidate",winner,"--length","3800","--warm","3","--reps","10")
run("candidate-tickets",winner,"--quality")
subprocess.run(["env","LD_LIBRARY_PATH=.","./quality",str(Path.home()/"models/qwen3.5-4b_w8a8_rk3588.rkllm"),"fixtures/tickets.txt"],check=True)
run("stable-candidate",winner,"--warm","3","--seconds","1860")
if winner != "tuned-dual":
    run("baseline-tickets","tuned-dual","--quality")
    run("stable-baseline","tuned-dual","--warm","3","--seconds","1860")
with (root/"stable-w8.log").open("w") as out:
    subprocess.run(["env","LD_LIBRARY_PATH=.","./baseline-matched",
                    str(Path.home()/"models/qwen3.5-4b_w8a8_rk3588.rkllm"),
                    "bench","512","128","65","fixtures/ids-512.txt"],
                   stdout=out,stderr=subprocess.STDOUT,check=True)
