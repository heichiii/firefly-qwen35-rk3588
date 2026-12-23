"""Create six fixed, 3800-token retrieval requests with a labelled record at different depths."""
import json
import random
from pathlib import Path
from compare import encode

rng=random.Random(3800128)
cities=["合肥","天津","武汉","长沙","重庆","南京","广州","青岛"]
types=["显示","供电","散热","断网","存储","打印"]
priority=["低","中","高"]
corpus=[]
for i in range(260):
    corpus.append(f"编号 BX-{20000+i}；城市 {rng.choice(cities)}；类别 {rng.choice(types)}；优先级 {rng.choice(priority)}。")
# Insert the complete target record at the requested depth. Filler is sliced
# at token boundaries while the queried record and the final instruction stay intact.
items=[]
for i,fraction in enumerate([.03,.18,.39,.58,.80,.95]):
    number=f"BX-{85000+i*17}"
    fields={"城市":cities[(3*i+1)%8],"类别":types[(i*5+2)%6],"优先级":priority[i%3]}
    inst=f"只查询编号 {number}。仅输出一个 JSON 对象，键为城市、类别、优先级，值照抄该编号记录。以下是交接档案。\n"
    chat=encode(inst+"PLACEHOLDER\n请按指定编号作答。",True)
    mark=encode("PLACEHOLDER")
    pos=next(j for j in range(len(chat)) if chat[j:j+len(mark)]==mark)
    head,tail=chat[:pos],chat[pos+len(mark):]
    record=encode(f"\n编号 {number}；城市 {fields['城市']}；类别 {fields['类别']}；优先级 {fields['优先级']}。\n")
    body=encode("\n".join(corpus[i*7:]))
    room=3800-len(head)-len(record)-len(tail)
    cut=int(fraction*room)
    ids=head+body[:cut]+record+body[cut:room]+tail
    assert len(ids)==3800
    items.append(dict(case=f"retrieval-{i}",ids=ids,answer=fields,record_start=len(head)+cut))
Path("results/long-retrieval-inputs.json").write_text(json.dumps(items,ensure_ascii=False))
