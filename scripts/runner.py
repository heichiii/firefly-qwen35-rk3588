"""Firefly local chat, smoke tests and single-instance deployment."""
import argparse
import ctypes
import json
import os
import re
import signal
import socket
import subprocess
import sys
import time
import urllib.request
from contextlib import contextmanager
from datetime import datetime
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

BACKENDS = ("rkllm", "mtp1", "mtp2")
MTP2_CHUNKS = {"mtp2": "128", "mtp2-long": "256"}
HOST = "127.0.0.1"
PORT = 18762
TEST_PORT = 18763
MODELS = Path.home() / "models"
W8 = MODELS / "qwen3.5-4b_w8a8_rk3588.rkllm"
CLI = Path("v012/bin/open_rknpu2_lm_infer")
UNIT = "llm-rk3588.service"
# Requests below only target our loopback child, even in shells with http_proxy.
LOCAL_HTTP = urllib.request.build_opener(urllib.request.ProxyHandler({}))


def rk_prompt(messages):
    # Validate the entire transcript and build a fallback for a cache miss.
    if not isinstance(messages, list) or not messages:
        raise ValueError("messages must be a nonempty list")
    lines = []
    for msg in messages:
        if not isinstance(msg, dict) or msg.get("role") not in ("system", "user", "assistant"):
            raise ValueError("invalid role")
        if not isinstance(msg.get("content"), str):
            raise ValueError("text content required")
        lines.append(msg["role"] + ": " + msg["content"])
    if messages[-1]["role"] != "user":
        raise ValueError("last message must be from user")
    if len(lines) == 1:
        return messages[0]["content"]
    return "以下是对话记录，请结合上下文仅回答最后一个用户问题。\n" + "\n".join(lines)


class RKHandler(BaseHTTPRequestHandler):
    def send_json(self, code, data):
        body = json.dumps(data, ensure_ascii=False).encode()
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path != "/v1/models":
            return self.send_error(404)
        self.send_json(200, {"object": "list", "data": [{"id": "rkllm", "object": "model"}]})

    def do_POST(self):
        if self.path != "/v1/chat/completions":
            return self.send_error(404)
        try:
            size = int(self.headers.get("Content-Length", "0"))
            if not 0 < size <= 65536:
                raise ValueError("invalid body size")
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict) or data.get("stream"):
                raise ValueError("only non-streaming requests supported")
            messages = data.get("messages")
            prompt = rk_prompt(messages)
            limit = data.get("max_tokens", 128)
            if type(limit) is not int or not 1 <= limit <= 1024:
                raise ValueError("max_tokens must be 1..1024")
        except ValueError as err:
            return self.send_json(400, {"error": str(err)})
        lib = self.server.lib
        reuse = bool(self.server.history and messages[:-1] == self.server.history
                     and data.get("cache_prompt", True))
        self.server.history = []
        if reuse:
            prompt = messages[-1]["content"]
        elif lib.chat_reset():
            return self.send_json(500, {"error": "KV reset failed"})
        before = lib.chat_size()
        reply = lib.chat_reply(prompt.encode(), limit)
        if not reply:
            return self.send_json(500, {"error": "RKLLM generation failed"})
        message = {"role": "assistant", "content": reply.decode().strip()}
        if data.get("cache_prompt", True):
            self.server.history = messages + [message]
        self.send_json(200, {"model": "rkllm", "object": "chat.completion",
                             "profile": dict(reuse=reuse, kv_before=before, kv_after=lib.chat_size(),
                                             first_monotonic=lib.chat_first()),
                             "choices": [{"index": 0, "message": message}]})


def serve(backend, port):
    if backend != "rkllm":
        args = [str(CLI), "-m", str(MODELS / "community"), "serve", "--port", str(port),
                "--prefill-ubatches", "2",
                "--spec-type", "draft-mtp", "--spec-draft-n-max", "1" if backend == "mtp1" else "2"]
        if backend in MTP2_CHUNKS:
            args += ["--ubatch-size", MTP2_CHUNKS[backend]]
        os.execv(args[0], args)

    lib = ctypes.CDLL(str(Path("librk_chat.so").resolve()))
    lib.chat_init.argtypes = [ctypes.c_char_p]
    lib.chat_reply.argtypes = [ctypes.c_char_p, ctypes.c_int]
    lib.chat_reply.restype = ctypes.c_char_p
    lib.chat_first.restype = ctypes.c_double
    lib.chat_close.restype = None
    model_path = os.fsencode(W8)
    if lib.chat_init(model_path):
        raise RuntimeError("Cannot load " + str(W8))
    signal.signal(signal.SIGTERM, signal.default_int_handler)
    try:
        with HTTPServer((HOST, port), RKHandler) as server:
            server.lib = lib
            server.history = []
            print(f"RKLLM ready at http://{HOST}:{port}/v1", flush=True)
            server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        lib.chat_close()


def deploy(backend):
    required = [W8, Path("librk_chat.so")] if backend == "rkllm" else [CLI, MODELS / "community"]
    for path in required:
        if not path.exists():
            raise SystemExit("Missing " + str(path))
    unit = Path.home() / ".config/systemd/user" / UNIT
    unit.parent.mkdir(parents=True, exist_ok=True)
    unit.write_text(f"""[Unit]
Description=RK3588 chat API ({backend})
[Service]
WorkingDirectory={Path.cwd()}
ExecStart="{sys.executable}" "{Path(__file__).resolve()}" serve {backend}
Restart=on-failure
RestartSec=10
[Install]
WantedBy=default.target
""")
    subprocess.run(["systemctl", "--user", "daemon-reload"], check=True)
    subprocess.run(["systemctl", "--user", "restart", UNIT], check=True)
    print(f"Starting {backend}. Check with curl http://{HOST}:{PORT}/v1/models")


def request(endpoint, payload=None):
    body = json.dumps(payload).encode() if payload else None
    req = urllib.request.Request(f"http://{HOST}:{TEST_PORT}/v1/{endpoint}", body,
                                 {"Content-Type": "application/json"})
    with LOCAL_HTTP.open(req, timeout=300 if body else 1) as response:
        return json.load(response)


@contextmanager
def local_model(backend):
    import fcntl
    Path("results").mkdir(exist_ok=True)
    # Both engines load weights before binding their port.
    with Path("results/.local-model.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("Another local test or chat is running. Exit it first.")
        with start_model(backend) as model:
            yield model


@contextmanager
def start_model(backend):
    for port in (PORT, TEST_PORT):
        with socket.socket() as sock:
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
            try:
                sock.bind((HOST, port))
            except OSError as e:
                hint = "make stop" if port == PORT else "exit the other chat or test"
                raise SystemExit(f"Port {port} busy: {hint}.") from e
    path = Path("results") / f"{backend}-local.log"
    print(f"Loading {backend} ... {path}", flush=True)
    with path.open("w") as log:
        proc = subprocess.Popen([sys.executable, __file__, "serve", backend, "--port", str(TEST_PORT)],
                                stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
        try:
            start = time.monotonic()
            deadline = start + 300
            report = start + 5
            last_error = None
            while proc.poll() is None and time.monotonic() < deadline:
                now = time.monotonic()
                if now >= report:
                    lines = path.read_text(errors="replace").splitlines()
                    last = lines[-1] if lines else ""
                    layer = re.search(r"loaded .*? layer (\d+/\d+)", last)
                    stage = f"layer {layer.group(1)}" if layer else last[:120] or "initializing"
                    print(f"Loading {backend} ({now-start:.0f}s): {stage}", flush=True)
                    report = now + 5
                try:
                    model = request("models")["data"][0]["id"]
                    if (model == "rkllm") != (backend == "rkllm") or proc.poll() is not None:
                        raise SystemExit(f"Unexpected server on port {TEST_PORT}: {model}")
                    break
                except OSError as err:
                    last_error = err
                    time.sleep(0.5)
            else:
                reason = f"exit {proc.returncode}" if proc.poll() is not None else f"timeout: {last_error}"
                raise SystemExit(f"{backend} failed to start ({reason}). See {path}")
            print(f"{backend} ready in {time.monotonic()-start:.1f}s", flush=True)
            yield model
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=30)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()


def turn(model, history, prompt):
    messages = history + [{"role": "user", "content": prompt}]
    start = time.monotonic()
    result = request("chat/completions", dict(model=model, messages=messages, temperature=0,
                     max_tokens=128, cache_prompt=True, stream=False, chat_template_kwargs={"enable_thinking": False}))
    elapsed = time.monotonic() - start
    text = result["choices"][0]["message"]["content"].strip()
    if not text:
        raise RuntimeError("empty answer")
    history.extend([messages[-1], {"role": "assistant", "content": text}])
    print(f"{text}  ({elapsed:.2f}s)", flush=True)
    return text, elapsed


def chat(model):
    history = []
    print("/reset 清空历史，/exit 退出")
    while True:
        try:
            prompt = input("你> ").strip()
        except EOFError:
            return
        if prompt == "/exit":
            return
        if prompt == "/reset":
            history.clear()
        elif prompt:
            turn(model, history, prompt)


TURNS = [
    ("请记住工单编号为 A731，城市为杭州。只回复编号。", "A731"),
    ("把城市改成苏州，编号不变。只回复更新后的城市。", "苏州"),
    ("现在的工单编号和城市是什么？只按 编号,城市 的格式回答。", "A731,苏州"),
]


def compare():
    Path("results").mkdir(exist_ok=True)
    path = Path("results") / datetime.now().strftime("multiturn-%Y%m%d-%H%M%S-%f.jsonl")
    print(path)
    with path.open("x", encoding="utf-8") as out:
        for backend in BACKENDS:
            history = []
            total = score = 0
            with local_model(backend) as model:
                for i, (prompt, expected) in enumerate(TURNS, 1):
                    print(f"{backend} #{i} {prompt}")
                    text, seconds = turn(model, history, prompt)
                    match = text == expected
                    total += seconds
                    score += match
                    row = dict(backend=backend, turn=i, prompt=prompt, expected=expected,
                               answer=text, exact=match, seconds=seconds)
                    print(json.dumps(row, ensure_ascii=False), file=out, flush=True)
            print(f"{backend}: exact {score}/{len(TURNS)}, total {total:.2f}s")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("action", choices=["smoke", "chat", "serve", "deploy", "compare"])
    parser.add_argument("backend", nargs="?", choices=BACKENDS + ("mtp2-long",))
    parser.add_argument("--port", type=int, default=PORT)
    args = parser.parse_args()
    if args.action in ("smoke", "chat", "compare"):
        signal.signal(signal.SIGTERM, signal.default_int_handler)
    if args.action == "compare":
        return compare()
    if not args.backend:
        parser.error("backend required")
    if args.action == "deploy":
        return deploy(args.backend)
    if args.action == "serve":
        return serve(args.backend, args.port)
    with local_model(args.backend) as model:
        if args.action == "chat":
            return chat(model)
        text, _ = turn(model, [], "中国的首都是哪座城市？请只回答城市名。")
        if "北京" not in text:
            raise SystemExit("Smoke failed: expected 北京")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        sys.exit(130)
