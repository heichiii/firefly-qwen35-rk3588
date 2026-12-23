"""Freeze paired prompts with identical document IDs and different last instructions."""
import json
import random
from pathlib import Path
from compare import encode

rng = random.Random(12013800)
cities = ["厦门","西安","成都","长春","武汉","南宁","大连","兰州"]
categories = ["网络","供电","散热","显示","存储","打印"]
levels = ["低","中","高"]
def ticket(number, fields):
    city, category, priority = fields.values()
    return f"\n编号 LX-{number}；城市 {city}；类别 {category}；优先级 {priority}。\n"
def fields():
    return {"城市":rng.choice(cities),"类别":rng.choice(categories),"优先级":rng.choice(levels)}

archive = encode("".join(ticket(10300+i,fields()) for i in range(260)))
marker = encode("PLACEHOLDER")
sets = {"control":[], "format":[]}
for case,fraction in enumerate((.05,.19,.36,.59,.77,.94)):
    number = 49600+case*41
    answer = fields()
    target = encode(ticket(number,answer))
    instruction = f"只查询编号 LX-{number}。仅输出一个 JSON 对象，键为城市、类别、优先级，值照抄该编号记录。以下是交接档案。\n"
    for arm,suffix in (("control","请按指定编号作答。"),("format","请按指定编号作答。回复的第一个字符必须是 {，最后一个字符必须是 }。不要输出 Markdown 代码围栏或说明。")):
        template = encode(instruction+"PLACEHOLDER\n"+suffix,True)
        split = next(i for i in range(len(template)) if template[i:i+len(marker)]==marker)
        left,right = template[:split],template[split+len(marker):]
        if arm=="control":
            length = 3800-len(left)-len(right)-len(target)
            at = int(length*fraction)
            distractors = archive[case*53:case*53+length]
            body = distractors[:at]+target+distractors[at:]
        ids = left+body+right
        assert len(ids)+64<=4096
        sets[arm].append(dict(case=f"lx-{case}",ids=ids,answer=answer,record_start=len(left)+at))
for arm,items in sets.items():
    Path(f"results/lx-{arm}-inputs.json").write_text(json.dumps(items,ensure_ascii=False),encoding="utf-8")
