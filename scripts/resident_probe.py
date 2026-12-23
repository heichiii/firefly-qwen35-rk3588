"""Resident MTP2 experiments on Firefly. Keep cache enabled for every request."""
import json
import argparse
import random
import os
import re
import shutil
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from threading import Event
from time import monotonic, strftime
import runner
from ticket_lookup import lookup_prompt


def report(offset):
    return "".join(f"工单{i+offset}，城市杭州，等待工程师回访。" for i in range(32)) + (
        "请用两百字分析这些工单的共性，提出具体的回访流程和质量检查建议。")


def archive_suite(send):
    """ABBA, two distinct documents. The query and archive swap positions only."""
    rng = random.Random(1214)
    def document(base):
        records = {base+i: {"城市":rng.choice(["上海","苏州","长沙","广州","厦门","青岛"]),
                            "类别":rng.choice(["显示","网络","散热","供电"]),
                            "优先级":rng.choice(["高","中","低"])} for i in range(32)}
        text = "".join(f"编号 BX-{key}；城市 {v['城市']}；类别 {v['类别']}；优先级 {v['优先级']}。\n"
                       for key,v in records.items())
        return text,records
    def query(label, arm, doc, key):
        archive,records = doc
        prompt = lookup_prompt(archive,f"BX-{key}",question_first=arm=="A")
        send(label,prompt,48,expected=records[key])
    docs = {n:document(n) for n in (20000,30000)}
    query("warm","A",document(10000),10001)
    for block,(arm,base) in enumerate([("A",20000),("B",20000),("B",30000),("A",30000)]):
        for i,offset in enumerate([2,17,29,8]):
            query(f"{arm}{block}-{i}",arm,docs[base],base+offset)
    query("old","B",docs[30000],30017)
    archive,records = docs[30000]
    changed = archive.replace("编号 BX-30017；城市 "+records[30017]["城市"],"编号 BX-30017；城市 西安")
    records[30017]["城市"] = "西安"
    query("edited","B",(changed,records),30017)


def run(name, root, suite):
    from profile_board import sample
    log = Path("results")/(name+"-local.log")
    stop = Event()
    start = monotonic()
    with ThreadPoolExecutor(1) as pool, (root/(name+".jsonl")).open("x") as out:
        worker = pool.submit(sample, stop, start, root/(name+".samples"))
        try:
            with runner.local_model(name) as model:
                def send(task, text, limit, history=None, expected=None):
                    if worker.done():
                        worker.result()
                    messages = (history or []) + [dict(role="user",content=text)]
                    begin = monotonic()-start
                    res = runner.request("chat/completions",dict(model=model,messages=messages,
                        temperature=0,seed=42,cache_prompt=True,stream=False,max_tokens=limit,
                        chat_template_kwargs={"enable_thinking":False}))
                    end = monotonic()-start
                    answer = res["choices"][0]["message"]["content"].strip()
                    usage = res["usage"]
                    timing = json.loads(re.findall(r'timings=(\{.*?\})(?=\s|$)', log.read_text())[-1])
                    row = dict(task=task,start=begin,end=end,seconds=end-begin,prompt=text,limit=limit,
                               answer=answer,expected=expected,usage=usage,timings=timing)
                    print(json.dumps(row,ensure_ascii=False),file=out,flush=True)
                    print(name,task,usage["prompt_tokens"],usage["prompt_tokens_details"]["cached_tokens"],
                          round(timing["prepare_ms"]),round(timing["ttft_ms"]),round(end-begin,3),
                          answer[:14],flush=True)
                    if history is not None:
                        history.extend([messages[-1],dict(role="assistant",content=answer)])
                def chat(tag):
                    history = []
                    for i,(prompt,expected) in enumerate(runner.TURNS,1):
                        send(tag+str(i),prompt,32,history,expected)
                if suite=="archive":
                    return archive_suite(send)
                send("warm","Reply OK",32,expected="OK")
                chat("before")
                send("first",report(0),64)
                send("resident1",report(100),64)
                send("resident2",report(200),64)
                chat("between")
                send("return",report(0),64)
                send("repeat",report(0),64)
                chat("after")
        finally:
            stop.set()
            if log.exists():
                shutil.copy(log,root/(name+".log"))
            worker.result()


if __name__=="__main__":
    os.environ.update(RUST_LOG="info",NO_COLOR="1")
    parser = argparse.ArgumentParser()
    parser.add_argument("suite",nargs="?",choices=["resident","archive"],default="resident")
    suite = parser.parse_args().suite
    root = Path("results")/strftime(suite+"-%Y%m%d-%H%M%S")
    root.mkdir(parents=True)
    print(root,flush=True)
    for name in (("mtp2-long","mtp2") if suite=="resident" else ("mtp2",)):
        run(name,root,suite)
