"""Run from Firefly project root with runner.py on the import path."""
import fcntl
import json
import re
import socket
import subprocess
import time
from pathlib import Path
from runner import CLI, MODELS, HOST, PORT, TEST_PORT, TURNS, request


def benchmark(enabled, run, out):
    cmd = [str(CLI), "-m", str(MODELS / "community"), "serve", "--port", str(TEST_PORT),
           "--prefill-ubatches", "2", "--spec-type", "draft-mtp", "--spec-draft-n-max", "2",
           "--ubatch-size", "128"]
    if not enabled:
        cmd.append("--no-cache-prompt")
    log = out.with_suffix(f".{run}.log")
    with log.open("x") as stream:
        proc = subprocess.Popen(cmd, stdout=stream, stderr=subprocess.STDOUT)
        try:
            for _ in range(600):
                if proc.poll() is not None:
                    raise RuntimeError(log.read_text()[-900:])
                try:
                    model = request("models")["data"][0]["id"]
                    break
                except OSError:
                    time.sleep(.25)
            else:
                raise TimeoutError("model startup")
            history = []
            for i, (prompt, expected) in enumerate([("Reply OK", "OK")] + TURNS):
                history.append(dict(role="user", content=prompt))
                payload = dict(model=model, messages=history, max_tokens=32, temperature=0,
                               seed=42, cache_prompt=enabled, chat_template_kwargs={"enable_thinking": False})
                offset = log.stat().st_size
                start = time.monotonic()
                result = request("chat/completions", payload)
                ms = round((time.monotonic() - start)*1000, 2)
                answer = result["choices"][0]["message"]["content"]
                usage = result["usage"]
                cached = usage["prompt_tokens_details"]["cached_tokens"]
                raw = log.read_bytes()[offset:].decode(errors="replace")
                matches = re.findall(r'timings(?:\x1b\[[0-9;]*m)*=(?:\x1b\[[0-9;]*m)*(\{[^\n]*?\})(?=\s|\x1b|$)', raw)
                timing = json.loads(matches[-1]) if matches else {}
                row = dict(run=run, cache=enabled, turn=i, wall_ms=ms, usage=usage, timings=timing,
                           answer=answer, expected=expected, payload=payload, command=cmd)
                with out.open("a") as file:
                    print(json.dumps(row), file=file)
                print(run, enabled, i, usage["prompt_tokens"], cached, ms, ascii(answer), timing, flush=True)
                if not enabled and cached:
                    raise RuntimeError("unexpected cache hit")
                # Replay identical reference history even if a response differs.
                if i:
                    history.append(dict(role="assistant", content=expected))
                else:
                    history.clear()
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=10)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


if __name__ == "__main__":
    Path("results").mkdir(exist_ok=True)
    with open("results/.local-model.lock", "a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        for port in (PORT, TEST_PORT, 18761):
            with socket.socket() as sock:
                sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
                sock.bind((HOST, port))
        out = Path("results") / time.strftime("kv-single-%Y%m%d-%H%M%S.jsonl")
        out.touch(exist_ok=False)
        print(out, flush=True)
        for run, enabled in enumerate([False, True, True, False], 1):
            benchmark(enabled, run, out)
