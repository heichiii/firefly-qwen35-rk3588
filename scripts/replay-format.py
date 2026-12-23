"""Replace the last instruction on the six original QA cases, retaining document IDs."""
import json
from pathlib import Path
from compare import encode
path=Path("results/long-retrieval-inputs.json")
items=json.loads(path.read_text())
mark=encode("PLACEHOLDER")
def suffix(text):
    template=encode("PLACEHOLDER\n"+text,True)
    at=next(i for i in range(len(template)) if template[i:i+len(mark)]==mark)
    return template[at+len(mark):]
old=suffix("请按指定编号作答。")
new=suffix("请按指定编号作答。回复的第一个字符必须是 {，最后一个字符必须是 }。不要输出 Markdown 代码围栏或说明。")
for item in items:
    assert item["ids"][-len(old):]==old
    item["ids"]=item["ids"][:-len(old)]+new
Path("results/original-format-inputs.json").write_text(json.dumps(items,ensure_ascii=False))
