"""Render timing comparisons from the two resident_report.py CSVs (Pillow, YaHei)."""
import csv
import sys
from functools import lru_cache
from pathlib import Path
from PIL import Image,ImageDraw,ImageFont


def rows(root):
    with (root/"requests.csv").open(encoding="utf-8-sig") as f:
        return list(csv.DictReader(f))


resident,archive = map(Path,sys.argv[1:])
base = rows(resident)
queries = rows(archive)
im = Image.new("RGB",(1800,1390),"#ffffff")
draw = ImageDraw.Draw(im)
ink,sub = "#15304a","#516880"
colors = ["#e69139","#3379bd","#158677"]


@lru_cache(None)
def font(size,bold):
    return ImageFont.truetype("msyhbd.ttc" if bold else "msyh.ttc",size)


def text(x,y,s,size=23,c=ink,bold=False,anchor="lm"):
    draw.text((x,y),s,fill=c,font=font(size,bold),anchor=anchor)


def bar(row,y,scale):
    total = float(row["wall_s"])
    first = float(row["ttft_s"])
    prep = float(row["prepare_s"])
    left = 364
    for sec,col in zip([prep,first-prep,total-first],colors):
        if sec*scale>=1:
            draw.rectangle((left,y-13,left+sec*scale,y+13),fill=col)
        left += scale*sec
    text(1390,y,f"{first:.2f}",22,anchor="rm")
    text(1530,y,f"{total:.2f}",22,ink,True,"rm")
    text(1740,y,row["cached"]+" / "+row["input"],22,anchor="rm")


def header(y,title,maximum):
    text(52,y,title,29,ink,True)
    for x,label in [(1390,"首字 s"),(1530,"整轮 s"),(1740,"命中 / 输入")]:
        text(x,y,label,21,sub,anchor="rm")
    scale=890/maximum
    for n in range(5):
        x=364+890*n/4
        text(x,y+38,f"{n*maximum/4:g}s",18,sub,anchor="mm")
    return scale


text(50,57,"RK3588   /   常驻推理和前缀复用",40,ink,True)
for i,label in enumerate(["引擎准备","其余首字等待","后续生成及返回"]):
    x=975+250*i
    draw.rectangle((x,44,x+30,70),fill=colors[i])
    text(x+42,57,label,22)
scale=header(142,"01    同一汇总请求，间隔插入其他任务",20)
for i,name in enumerate(["mtp2-long","mtp2"]):
    for j,(task,tag) in enumerate([("first","首次"),("return","切回"),("repeat","重发")]):
        r=next(r for r in base if r["backend"]==name and r["task"]==task)
        y=226+i*158+j*46
        text(54,y,("256 行" if not i else "128 行")+"    "+tag)
        bar(r,y,scale)
text(54,530,"首次和切回都没有命中前缀。重发紧跟切回，完整输入保持不变。各行均不计模型加载。",22,sub)
block=[r for r in queries if r["task"][0] in "AB"]
maximum=max(4,4*int(max(float(r["wall_s"]) for r in block)/4+1))
scale=header(605,"02    MTP2 128 行 · 同一档案连续换四个编号",maximum)
for i,r in enumerate(block):
    task=r["task"]
    y=686+i*39+(i//4)*12
    if i%4==0:
        draw.line((54,y-20,1740,y-20),fill="#d8e0e9")
    text(54,y,("提问在前" if task[0]=="A" else "档案在前")+"   "+("甲" if i<8 else "乙")+"  ·  "+str(i%4+1),21)
    bar(r,y,scale)
text(54,1350,"甲乙为两份独立档案，每组首条含档案处理时间。横轴为秒，上下两图各用独立刻度。",21,sub)
im.save(archive/"comparison.png")
