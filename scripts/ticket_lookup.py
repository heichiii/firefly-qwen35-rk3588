"""Batch ticket lookup on Firefly. Keep a single resident MTP2 instance."""
import argparse
import json
from pathlib import Path
import re
import time

import runner


def lookup_prompt(archive, ticket, *, question_first=False):
    if not archive.strip() or not re.fullmatch(r"BX-[0-9]+", ticket):
        raise ValueError("Expected nonempty archive and BX-number")
    archive = archive.rstrip("\r\n")+"\n"
    question = f"只查询编号 {ticket}。\n"
    body = question+archive if question_first else archive+question
    return body+"仅输出一个 JSON 对象，键为城市、类别、优先级，值照抄指定编号记录。不要输出代码围栏或说明。"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive",type=Path)
    parser.add_argument("tickets",nargs="+")
    args = parser.parse_args()
    archive = args.archive.read_text(encoding="utf-8-sig")
    prompts = [lookup_prompt(archive,ticket) for ticket in args.tickets]
    with runner.local_model("mtp2") as model:
        for ticket,prompt in zip(args.tickets,prompts):
            start = time.monotonic()
            response = runner.request("chat/completions",dict(model=model,
                messages=[dict(role="user",content=prompt)],temperature=0,seed=42,
                cache_prompt=True,stream=False,max_tokens=48,chat_template_kwargs={"enable_thinking":False}))
            text = response["choices"][0]["message"]["content"].strip()
            result = dict(ticket=ticket,seconds=time.monotonic()-start,usage=response["usage"])
            try:
                record = json.loads(text)
            except ValueError:
                record = None
            if (isinstance(record,dict) and set(record)=={"城市","类别","优先级"}
                    and all(isinstance(v,str) for v in record.values())):
                result["answer"] = record
            else:
                result.update(error="unexpected response format",raw=text)
            print(json.dumps(result,ensure_ascii=False),flush=True)


if __name__=="__main__":
    main()
