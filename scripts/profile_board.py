"""Run on Firefly. Collect samples and request boundaries on CLOCK_MONOTONIC."""
import json
import os
import re
import shutil
import subprocess
import time
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
from threading import Event
import runner

clock = time.monotonic
dev = Path("/sys/class/devfreq")
freq = sorted(Path("/sys/devices/system/cpu/cpufreq").glob("policy*/scaling_cur_freq"))
npu = next(dev.glob("*npu/cur_freq"))
temps = {(p/"type").read_text().strip(): p/"temp" for p in Path("/sys/class/thermal").glob("thermal_zone*")}


def cpu():
    return [list(map(int, line.split()[1:9])) for line in Path("/proc/stat").read_text().splitlines()[:9]]


def sample(stop, start, path):
    # Only a fixed reader needs debugfs access. No request data goes to the shell.
    reader = 'while read -r _; do read -r line < /sys/kernel/debug/rknpu/load; echo "$line"; done'
    with subprocess.Popen(["sudo","-n","/bin/sh","-c",reader],
                          stdin=subprocess.PIPE,stdout=subprocess.PIPE,text=True) as pipe:
        try:
            collect(stop, start, path, pipe)
        finally:
            pipe.stdin.close()


def collect(stop, start, path, pipe):
    old = cpu()
    last = clock()
    with path.open("w") as out:
        while not stop.wait(max(0, last + .1 - clock())):
            now = clock()
            current = cpu()
            busy = []
            for a, b in zip(old, current):
                total = sum(b) - sum(a)
                idle = sum(b[3:5]) - sum(a[3:5])
                busy.append(round(100*(total-idle)/total, 2) if total else None)
            old, last = current, now
            print("read",file=pipe.stdin,flush=True)
            load = pipe.stdout.readline()
            if len(re.findall(r"(\d+)%",load)) != 3:
                raise RuntimeError("Missing NPU counters: "+load)
            row = dict(t=now-start, cpu=busy, cpu_mhz=[int(p.read_text())/1000 for p in freq],
                       npu=list(map(int,re.findall(r"(\d+)%",load))), npu_mhz=int(npu.read_text())/1e6,
                       ddr=int((dev/"dmc/load").read_text().split("@")[0]),
                       ddr_mhz=int((dev/"dmc/cur_freq").read_text())/1e6,
                       temp={k:int(p.read_text())/1000 for k,p in temps.items()},
                       read_ms=(clock()-now)*1000)
            print(json.dumps(row), file=out, flush=True)


def run(name, root):
    start = clock()
    events = []
    stop = Event()
    log = Path("results") / (name+"-local.log")
    def mark(label):
        events.append(dict(label=label, t=clock()-start))
    with ThreadPoolExecutor(1) as pool:
        worker = pool.submit(sample, stop, start, root/(name+".jsonl"))
        try:
            mark("idle")
            time.sleep(1)
            mark("load")
            with runner.local_model(name) as model:
                history = []
                report = "".join(f"工单{i}，城市杭州，等待工程师回访。" for i in range(32))
                report += "请用两百字分析这些工单的共性，提出具体的回访流程和质量检查建议。"
                for i,(prompt, expected) in enumerate([("Reply OK","OK")] + runner.TURNS + [(report,None)]):
                    if worker.done():
                        worker.result()
                    if expected is None:
                        history = []
                    mark("report" if expected is None else ("warm" if not i else "turn"+str(i)))
                    messages = history + [dict(role="user",content=prompt)]
                    res = runner.request("chat/completions",dict(model=model,messages=messages,
                        max_tokens=64 if expected is None else 32,seed=42,temperature=0,cache_prompt=True,stream=False,
                        chat_template_kwargs=dict(enable_thinking=False)))
                    end = clock()-start
                    msg = res["choices"][0]["message"]
                    event = events[-1]
                    event.update(end=end, answer=msg["content"].strip(),expected=expected,prompt=prompt)
                    if name=="rkllm":
                        info = res["profile"]
                        event.update(info, first=info["first_monotonic"]-start)
                    else:
                        rows = re.findall(r'timings=(\{.*?\})(?=\s|$)',log.read_text())
                        info = json.loads(rows[i])
                        event.update(usage=res["usage"], timings=info,first=event["t"]+info["ttft_ms"]/1000)
                    print(name,event["label"],event["answer"],res.get("usage",res.get("profile")),flush=True)
                    if i:
                        history = messages + [dict(role="assistant",content=event["answer"])]
                mark("unload")
            mark("cool")
            time.sleep(1)
            mark("end")
        finally:
            stop.set()
            (root/(name+".json")).write_text(json.dumps(events,ensure_ascii=False,indent=2))
            if log.exists():
                shutil.copy(log,root/(name+".log"))
            worker.result()


if __name__ == "__main__":
    os.environ.update(RUST_LOG="info",NO_COLOR="1")
    root = Path("results")/time.strftime("profile-%Y%m%d-%H%M%S")
    root.mkdir(parents=True)
    print(root,flush=True)
    for name in (*runner.BACKENDS,"mtp2-long"):
        run(name,root)
