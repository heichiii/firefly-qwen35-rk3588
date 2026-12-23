"""Streaming terminal chat on Firefly. Run next to runner.py."""
import argparse
import json
import time
import urllib.error
import urllib.request
from contextlib import nullcontext
from http.client import HTTPException

import runner


def token_limit(value):
    value = int(value)
    if value <= 0:
        raise ValueError("请输入正整数")
    return value


def read_stream(response, stats):
    """Read the community engine's one-line SSE events through [DONE]."""
    for line in response:
        if not line.startswith(b"data:"):
            continue
        data = line[5:].strip()
        if data == b"[DONE]":
            return
        event = json.loads(data)
        if event.get("error"):
            raise RuntimeError(event["error"])
        if event.get("usage"):
            stats.update(event["usage"])
        for choice in event["choices"]:
            if choice.get("finish_reason"):
                stats["finish_reason"] = choice["finish_reason"]
            text = choice.get("delta", {}).get("content")
            if text:
                yield text
    raise RuntimeError("响应提前结束，未收到 [DONE]")


def turn(url, model, history, prompt, max_tokens):
    user = {"role": "user", "content": prompt}
    payload = dict(model=model, messages=history + [user], temperature=0,
                   max_tokens=max_tokens, cache_prompt=True, stream=True,
                   stream_options={"include_usage": True},
                   chat_template_kwargs={"enable_thinking": False})
    request = urllib.request.Request(url + "/chat/completions", json.dumps(payload).encode(),
                                     {"Content-Type": "application/json", "Accept": "text/event-stream"})
    parts = []
    stats = {}
    first = None
    start = time.monotonic()
    with runner.LOCAL_HTTP.open(request, timeout=300) as response:
        if response.headers.get_content_type() != "text/event-stream":
            raise RuntimeError("当前服务没有返回 SSE 流，请确认使用社区版引擎")
        for text in read_stream(response, stats):
            if first is None and text.strip():
                first = time.monotonic() - start
            print(text, end="", flush=True)
            parts.append(text)
    elapsed = time.monotonic() - start
    if first is None:
        raise RuntimeError("没有收到正文")
    history.extend([user, {"role": "assistant", "content": "".join(parts).strip()}])
    count = stats.get("completion_tokens")
    usage = f"  输出 {count}/{max_tokens} Token" if count is not None else ""
    print(f"\n首字 {first:.2f}s  整轮 {elapsed:.2f}s{usage}", flush=True)
    if stats.get("finish_reason") == "length":
        print("已达生成长度限制，可输入“继续”接着回答。")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--max-tokens", type=token_limit, default=512,
                        help="每轮最多生成的 Token 数，默认 512")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--backend", choices=("mtp1", "mtp2", "mtp2-long"), default="mtp2")
    mode.add_argument("--connect", type=int, choices=(runner.PORT, runner.TEST_PORT),
                      help="只连接已启动的社区版服务，退出时保留服务")
    args = parser.parse_args()
    url = f"http://{runner.HOST}:{args.connect or runner.TEST_PORT}/v1"
    if args.connect:
        with runner.LOCAL_HTTP.open(url + "/models", timeout=5) as response:
            model = json.load(response)["data"][0]["id"]
        if model == "rkllm":
            raise SystemExit("当前 RKLLM 接口只支持非流式输出")
        session = nullcontext(model)
    else:
        session = runner.local_model(args.backend)

    with session as model:
        limit = args.max_tokens
        print(f"{model} | 流式输出 | 每轮上限 {limit} Token")
        print("/max 1024 修改上限，/max 查看上限，/reset 清空历史，/exit 退出")
        history = []
        while True:
            try:
                prompt = input("你> ").strip()
            except EOFError:
                return
            if prompt == "/exit":
                return
            if prompt == "/reset":
                history.clear()
            elif prompt and prompt.split()[0] == "/max":
                command = prompt.split(maxsplit=1)
                if len(command) == 2:
                    try:
                        limit = token_limit(command[1])
                    except ValueError:
                        print("请输入正整数，例如 /max 1024")
                print(f"每轮上限 {limit} Token")
            elif prompt:
                try:
                    turn(url, model, history, prompt, limit)
                except urllib.error.HTTPError as exc:
                    with exc:
                        detail = exc.read(1024).decode("utf-8", "replace")
                    print(f"本轮未保存。HTTP {exc.code} {detail}")
                    if "context" in detail.lower():
                        print("可用 /max 调低上限，或用 /reset 清空历史。")
                except (OSError, HTTPException, ValueError, KeyError, RuntimeError) as exc:
                    print(f"\n本轮未保存，请重试。{exc}")


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print()
    except OSError as exc:
        raise SystemExit(f"无法连接服务。{exc}") from exc
