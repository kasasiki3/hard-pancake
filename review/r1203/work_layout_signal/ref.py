import sys; sys.path.insert(0,"review/r1203/work_layout_signal")
from lib import *
import math, numpy as np
from collections import defaultdict
cu=build()
POW={"GND","VBUS","+3V3","+5V","GND_ISO"}
def short(n): return n.encode('ascii','replace').decode().replace("?","")
def isphase(n): return n.startswith("Net-(J") and "Pin_1" in n
def classify_pt(layer,x,y):
    p=Point(x,y)
    for n,g in cu[layer].items():
        if g.contains(p) or g.distance(p)<1e-6: return n
    return "VOID"
adj={"F":"In1","B":"In2"}
# sample each signal track at 0.25mm
res=defaultdict(lambda: defaultdict(float))
bad=defaultdict(list)
for l in ("F","B"):
    for t in G["layers"][l]["tracks"]:
        n=t["net"]
        if n in POW or isphase(n) or t["w"]>0.5: continue
        L=math.hypot(t["x2"]-t["x1"],t["y2"]-t["y1"]); k=max(1,int(L/0.25))
        for i in range(k):
            f=(i+.5)/k; x=t["x1"]+(t["x2"]-t["x1"])*f; y=t["y1"]+(t["y2"]-t["y1"])*f
            c=classify_pt(adj[l],x,y)
            res[(n,l)][c]+=L/k
            if c!="GND": bad[(n,l)].append((round(x,1),round(y,1),c))
tot=defaultdict(float)
for (n,l),d in sorted(res.items()):
    s=sum(d.values()); g=d.get("GND",0)
    if s-g>0.3:
        print("%-24s %s len %5.1f  not-GND-beneath(%s) %5.1f : %s"%(short(n),l,s,adj[l],s-g,{short(k):round(v,1) for k,v in d.items() if k!="GND"}))
print("---- VOID detail")
for (n,l),pts in sorted(bad.items()):
    v=[p for p in pts if p[2]=="VOID"]
    if len(v)>=8 or (l=="B" and len(v)>=4):
        # cluster
        xs=[p[0] for p in v]; ys=[p[1] for p in v]
        print(short(n),l,"void samples",len(v),"x %.1f..%.1f y %.1f..%.1f"%(min(xs),max(xs),min(ys),max(ys)))
