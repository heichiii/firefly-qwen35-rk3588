"""python scripts/plot_board.py results/profile-...  (Pillow, Microsoft YaHei)"""
import csv
import json
import math
import sys
from pathlib import Path
from statistics import mean, median
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont

root = Path(sys.argv[1])
names = ["rkllm","mtp1","mtp2","mtp2-long"]
titles = ["RKLLM  W8A8","MTP1","MTP2  /  128","MTP2 Long  /  256"]
labels = dict(idle="空闲", load="加载", warm="预热", turn1="记编号", turn2="改城市",
              turn3="查工单", report="独立汇总", unload="卸载", cool="观察")
data = {}
segments = []
all_rows = []
for name in names:
    events = json.loads((root/(name+".json")).read_text(encoding="utf8"))
    samples = [json.loads(s) for s in (root/(name+".jsonl")).read_text().splitlines()]
    assert [e["label"] for e in events] == list(labels)+["end"]
    assert all(e["answer"]==e["expected"] for e in events[3:6])
    assert all(0 < b["t"]-a["t"] < .5 for a,b in zip(samples,samples[1:]))
    if name=="rkllm":
        assert [e["reuse"] for e in events[2:7]]==[False,False,True,True,False]
        assert events[6]["kv_before"]==0
    else:
        assert all(e["usage"]["prompt_tokens_details"]["cached_tokens"]>0 for e in events[4:6])
    spans = []
    for e,nxt in zip(events,events[1:]):
        tag = e["label"]
        if "first" in e:
            assert e["t"] < e["first"] < e["end"] <= nxt["t"]
            left = e["t"]
            if "timings" in e:
                prep = left + (e["timings"]["queue_ms"]+e["timings"]["prepare_ms"])/1000
                assert left < prep < e["first"]
                spans.append((tag,"准备",left,prep))
                left = prep
            spans.extend([(tag,"预填充至首字" if "timings" in e else "首字前",left,e["first"]),(tag,"生成",e["first"],e["end"]),
                          ("gap","间隔",e["end"],nxt["t"])])
        else:
            spans.append((tag,labels[tag],e["t"],nxt["t"]))
    rows = []
    for s in samples:
        t = s["t"]
        tag,phase,_,_ = next(span for span in spans if span[2]<=t<span[3])
        r = dict(backend=name,t=t,task=tag,phase=phase,cpu=s["cpu"][0],npu=mean(s["npu"]),ddr=s["ddr"],
                 cpu_mhz=max(s["cpu_mhz"]),npu_mhz=s["npu_mhz"],ddr_mhz=s["ddr_mhz"],
                 soc=s["temp"]["soc-thermal"],npu_c=s["temp"]["npu-thermal"],read_ms=s["read_ms"])
        for key,values in [("cpu",s["cpu"][1:]),("npu",s["npu"]),("policy_mhz",s["cpu_mhz"])]:
            r.update({key+str(i):v for i,v in enumerate(values)})
        r.update(s["temp"])
        rows.append(r)
    all_rows.extend(rows)
    data[name] = (events,spans,rows)
    print(name,len(rows),"read ms",round(median(r["read_ms"] for r in rows),2),
          "chat",round(sum(e["end"]-e["t"] for e in events[3:6]),3),
          "peak",max(r["soc"] for r in rows), "report",events[6].get("usage"))
    for tag,phase,a,b in spans:
        part = [r for r in rows if a<=r["t"]<b]
        rec = dict(backend=name,task=tag,phase=phase,start_s=a,end_s=b,duration_s=b-a,n=len(part))
        for k in ["cpu","npu","ddr","cpu_mhz","npu_mhz","ddr_mhz","soc","npu_c"]:
            rec[k] = round(mean(r[k] for r in part),2) if part else None
        segments.append(rec)
        if tag in ("load","report"):
            print(tag,phase,round(b-a,3),*[rec[k] for k in ("cpu","npu","ddr","ddr_mhz","soc")])
for path,rows in [("timeline.csv",all_rows),("phases.csv",segments)]:
    with (root/path).open("w",encoding="utf-8-sig",newline="") as f:
        out = csv.DictWriter(f,fieldnames=rows[0].keys())
        out.writeheader()
        out.writerows(rows)

ink = "#162f48"
muted = "#516880"
blue,green,orange,red = "#2259bd","#008270","#bd570d","#bf3861"
@lru_cache(None)
def font(size,bold):
    return ImageFont.truetype("msyhbd.ttc" if bold else "msyh.ttc",size)
def txt(x,y,s,size=22,c=ink,bold=False,anchor="lm"):
    d.text((x,y),s,font=font(size,bold),fill=c,anchor=anchor)
def line(coords,c,w=1):
    d.line(coords,fill=c,width=w)
lo = math.floor(min(min(r["soc"],r["npu_c"]) for r in all_rows)/5)*5
hi = math.ceil(max(max(r["soc"],r["npu_c"]) for r in all_rows)/5)*5
metrics = [("CPU 忙碌率","%",0,100,[("cpu",blue)]),("NPU 三核均值","%",0,100,[("npu",green)]),
           ("DDR 负载","%",0,100,[("ddr",orange)]),
           ("频率","MHz",0,2500,[("cpu_mhz",blue),("ddr_mhz",orange),("npu_mhz",green)]),
           ("温度","°C",lo,hi,[("npu_c",green),("soc",red)])]
def panel(name,x,w,a,b,step,show_axis,heading,mode):
    events,spans,rows = data[name]
    cutoff = events[6]["end"] if mode=="report" else b
    X = lambda t: x+w*(t-a)/(b-a)
    txt(x,177,heading,28,ink,True)
    y = 248
    for j,(title,unit,mn,mx,series) in enumerate(metrics):
        top = y+j*163
        bot = top+138
        if show_axis:
            txt(35,top+52,title,22,ink,True)
            txt(35,top+86,unit,21,muted)
            for v,yy in [(mn,bot),(mx,top)]:
                txt(x-12,yy,str(v),18,muted,anchor="rm")
        for tag,phase,left,right in spans:
            if right<=a or left>=cutoff: continue
            bg = {"准备":"#ffeacf","预填充至首字":"#dceafd","首字前":"#dceafd","生成":"#d9f4e9","加载":"#ede9f8"}.get(phase,"#f1f4f7")
            L,R = X(max(a,left)),X(min(b,right))
            d.rectangle((L,top,R,bot),fill=bg)
            if phase!="间隔":
                line((L,top,L,bot),"#abbccc")
        for yy in (top,(top+bot)/2,bot):
            line((x,yy,x+w,yy),"#c6d4df")
        for key,color in series:
            pts = [(X(r["t"]),bot-(bot-top)*(r[key]-mn)/(mx-mn)) for r in rows if a<=r["t"]<=cutoff]
            if len(pts)>1: d.line(pts,fill=color,width=3,joint="curve")
    for i in range(int((b-a)/step)+1):
        tx = X(a+i*step)
        txt(tx,1070,str(i*step),19,muted,anchor="mm")
    for e,n in zip(events,events[1:]):
        if e["t"]<a or e["t"]>=cutoff: continue
        l,r = X(e["t"]),X(min(b,n["t"]))
        if r-l>50 or (mode=="zoom" and "first" in e):
            label = labels[e["label"]]
            if r-l<82: label = dict(turn1="①",turn2="②",turn3="③",warm="热").get(e["label"],label)
            txt((l+r)/2,220,label,18,muted,anchor="mm")
        line((l,234,r-1 if r-l>1 else r,234),muted,2)

def canvas(title,sub):
    global im,d
    im = Image.new("RGB",(2200,1190),"white")
    d = ImageDraw.Draw(im)
    txt(35,52,title,40,ink,True)
    txt(36,111,sub,24,muted)
    for x,col,s in [(1340,"#ede9f8","加载"),(1470,"#ffeacf","MTP 准备"),(1640,"#dceafd","至首 Token"),(1920,"#d9f4e9","后续生成")]:
        d.rectangle((x,95,x+30,125),fill=col)
        txt(x+40,110,s,22)
    for x,col,s in [(35,blue,"CPU（频率取三簇最高）"),(425,green,"NPU"),(555,orange,"DDR"),(690,red,"SoC 温度")]:
        line((x,1140,x+37,1140),col,5)
        txt(x+48,1140,s,22)
    txt(2160,1140,"约 100 ms / 点     ·     DDR 为 DMC 负载读数，非实测带宽",22,muted,anchor="rm")

canvas("四方案对比   /   独立工单汇总","同一份 32 张工单，最多生成 64 Token。横轴为请求发出后的秒数，白色空段表示请求已结束。")
duration = math.ceil(max(e[6]["end"]-e[6]["t"] for e,_,_ in data.values())/5)*5
for i,name in enumerate(names):
    e = data[name][0][6]
    panel(name,233+492*i,458,e["t"],e["t"]+duration,5,i==0,
          titles[i]+"   ·   %.2f s"%(e["end"]-e["t"]),"report")
im.save(root/"overview.png")
for name,title in zip(names,titles):
    e = data[name][0]
    canvas(title+"   /   从启动到退出","① 记编号    ② 改城市    ③ 查工单    ·    汇总另起对话    ·    灰底含空闲、卸载和退出后观察")
    panel(name,233,700,0,e[-1]["t"],max(2,math.ceil(e[-1]["t"]/10)),True,"全程   /   从采样开始计秒","full")
    panel(name,1010,1140,e[2]["t"],e[6]["end"],2,False,"推理放大   /   从预热开始计秒","zoom")
    im.save(root/(name+".png"))

# Bundle the plots and point data so the viewer also works offline.
import base64
payload = {}
for name,title in zip(names,titles):
    events,_,rows = data[name]
    payload[name] = dict(title=title, rows=rows, start=events[2]["t"], stop=events[6]["end"],
                         end=events[-1]["t"], phases=[s for s in segments if s["backend"]==name and s["task"]!="gap"],
                         image=base64.b64encode((root/(name+".png")).read_bytes()).decode())
template = Path(__file__).with_name("board_view.html").read_text(encoding="utf8")
(root/"profile.html").write_text(template.replace("/*DATA*/",json.dumps(payload,ensure_ascii=False))
                               .replace("/*LABELS*/",json.dumps(labels,ensure_ascii=False)),encoding="utf8")
