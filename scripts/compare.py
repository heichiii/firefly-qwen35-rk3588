"""Run a resident, single-request comparison on the Firefly under performance.sh."""
import argparse
import json
import os
import re
import subprocess
import time
import urllib.request
from pathlib import Path

cli = "v012/bin/open_rknpu2_lm_infer"
model = str(Path.home() / "models/community")
root = Path("results")
root.mkdir(exist_ok=True)
local_http = urllib.request.build_opener(urllib.request.ProxyHandler({}))
url = "http://127.0.0.1:18761/v1"

def encode(text, chat=False):
    args = [cli, "-m", model, "tokenize"]
    if chat:
        args.append("--conversation")
    return json.loads(subprocess.check_output(args, input=text.encode()))["tokens"]

def prompts():
    path = root / "prompts.json"
    if not path.exists():
        path = Path("fixtures/prompts.json")
    if not path.exists():
        path = root / "prompts.json"
        article = Path("reference.md").read_text()
        question = "Read the following technical report. Write a detailed explanation of its experimental design, quantitative findings and limitations for a graduate engineering class. Discuss each stage separately.\n\n"
        head = encode(question + "PLACEHOLDER", True)
        marker = encode("PLACEHOLDER")
        split = next(i for i in range(len(head)) if head[i:i+len(marker)] == marker)
        tail = head[split+len(marker):]
        body = encode(article)
        items = {str(n):head[:split]+body[:n-split-len(tail)]+tail for n in (128,512,3800)}
        assert all(len(ids)==int(n) for n,ids in items.items())
        path.write_text(json.dumps(items))
    return json.loads(path.read_text())

def run(args):
    ids = prompts()[str(args.length)]
    cmd = [cli,"-m",model,"serve","--port","18761","--prefill-ubatches",str(args.ub)]
    if not args.cache_prompt:
        cmd.append("--no-cache-prompt")
    if args.chunk:
        cmd += ["--ubatch-size",str(args.chunk)]
    if args.checkpoints is not None:
        cmd += ["--ctx-checkpoints",str(args.checkpoints)]
    if args.depth:
        cmd += ["--spec-type","draft-mtp","--spec-draft-n-max",str(args.depth)]
    if args.pmin:
        cmd += ["--spec-draft-p-min", str(args.pmin)]
    if args.compress:
        cmd.append("--compress-w8a8")
    log = root / (args.label+".server")
    out = root / (args.label+".jsonl")
    with log.open("wb") as err, out.open("w") as data:
        server = subprocess.Popen(cmd,stdout=err,stderr=err,env={**os.environ,"RUST_LOG":"info","NO_COLOR":"1"})
        try:
            for _ in range(180):
                if server.poll() is not None:
                    raise RuntimeError(log.read_text()[-1500:])
                try:
                    with local_http.open(url+"/models",timeout=1) as listed:
                        model_id = json.load(listed)["data"][0]["id"]
                        break
                except OSError:
                    time.sleep(1)
            else:
                raise TimeoutError("Community server did not start within 180 attempts")
            suite = json.loads(Path(args.holdout_file).read_text(encoding="utf-8")) if args.holdout else {}
            if args.long_retrieval:
                suite = {row["case"]:row["ids"] for row in json.loads(Path(args.retrieval_file).read_text(encoding="utf-8"))}
            tickets = json.loads(Path("fixtures/tickets-test.json").read_text()) if args.quality else []
            begin = time.monotonic()
            i = 0
            count = len(tickets) if tickets else args.reps+args.warm
            if suite:
                count *= len(suite)
            while i < count or time.monotonic()-begin < args.seconds:
                case = list(suite)[i%len(suite)] if suite else None
                if case:
                    ids = suite[case]
                payload = dict(model=model_id,prompt=ids,max_tokens=args.output,temperature=0,seed=42,cache_prompt=args.cache_prompt)
                endpoint = "/completions"
                if tickets:
                    endpoint = "/chat/completions"
                    payload.pop("prompt")
                    payload.update(messages=[{"role":"user","content":tickets[i]["prompt"]}],
                                   chat_template_kwargs={"enable_thinking":False})
                req = urllib.request.Request(url+endpoint,json.dumps(payload).encode(),{"Content-Type":"application/json"})
                start = time.monotonic()
                with local_http.open(req,timeout=240) as resp:
                    result = json.load(resp)
                wall_ms = (time.monotonic()-start)*1000
                rows = re.findall(r'timings(?:\x1b\[[0-9;]*m)*=(?:\x1b\[[0-9;]*m)*(\{[^\n]*?\})(?=\s|\x1b)',log.read_text())
                timings = json.loads(rows[-1])
                usage = result["usage"]
                record = dict(elapsed_s=time.monotonic()-begin, unix_s=time.time(), iteration=i,case=case,warm=i<args.warm*(len(suite) or 1),command=cmd,wall_ms=wall_ms,usage=usage,
                              timings=timings,output=result["choices"][0].get("text",result["choices"][0].get("message",{}).get("content","")))
                print(json.dumps(record,ensure_ascii=False),file=data,flush=True)
                assert bool(tickets) or usage["prompt_tokens"]==len(ids)
                assert args.cache_prompt or usage["prompt_tokens_details"]["cached_tokens"]==0
                print(args.label, i, usage["completion_tokens"], round((usage["completion_tokens"]-1)*1000/timings["decode_ms"],3),flush=True)
                i += 1
        finally:
            server.terminate()
            server.wait(timeout=30)

if __name__=="__main__":
    p=argparse.ArgumentParser()
    for key,default in dict(length=512,output=128,ub=1,depth=0,reps=3,warm=1).items():
        p.add_argument("--"+key,type=int,default=default)
    p.add_argument("--label",required=True)
    p.add_argument("--pmin",type=float,default=0)
    p.add_argument("--chunk",type=int,default=None)
    p.add_argument("--checkpoints",type=int,default=None)
    p.add_argument("--cache-prompt",action="store_true")
    p.add_argument("--seconds",type=int,default=0)
    p.add_argument("--retrieval-file",default="results/long-retrieval-inputs.json")
    p.add_argument("--long-retrieval",action="store_true")
    p.add_argument("--holdout-file",default="fixtures/holdout-inputs.json")
    p.add_argument("--holdout",action="store_true")
    p.add_argument("--quality",action="store_true")
    p.add_argument("--compress",action="store_true")
    args = p.parse_args()
    if args.long_retrieval and not Path(args.retrieval_file).exists() and args.retrieval_file == p.get_default("retrieval_file"):
        args.retrieval_file = "fixtures/long-retrieval-inputs.json"
    run(args)
