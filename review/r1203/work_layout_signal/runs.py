import sys; sys.path.insert(0,"review/r1203/work_layout_signal")
from lib import *
import math
cu=build()
def short(n): return n.encode('ascii','replace').decode().replace("?","")
# classify with a small tolerance: point is "GND" if within 0.0 of GND poly; VOID if nothing within 0.35mm (track half-width + gap); otherwise other
def cls(layer,x,y,tol=0.0):
    p=Point(x,y)
    best=None
    for n,g in cu[layer].items():
        d=g.distance(p)
        if d<=tol:
            return n
    return "VOID"
def runs(net,layer,adj):
    out=[]
    for t in G["layers"][layer]["tracks"]:
        if t["net"]!=net: continue
        L=math.hypot(t["x2"]-t["x1"],t["y2"]-t["y1"]); k=max(1,int(L/0.2))
        for i in range(k):
            f=(i+.5)/k; x=t["x1"]+(t["x2"]-t["x1"])*f; y=t["y1"]+(t["y2"]-t["y1"])*f
            out.append((x,y,cls(adj,x,y),L/k))
    return out
import sys
nets=sys.argv[1:]
for n in nets:
    r=runs(n,"B","In2")
    tot=sum(s[3] for s in r)
    from collections import defaultdict
    agg=defaultdict(float)
    for x,y,c,l in r: agg[c]+=l
    print(short(n),"B total %.1f"%tot,{short(k):round(v,1) for k,v in agg.items()})
    # list runs of non-GND, non-self
    cur=None
    for x,y,c,l in r:
        if c in("GND",n): 
            if cur: print("   run",short(cur[0]),"%.1f mm from (%.1f,%.1f) to (%.1f,%.1f)"%(cur[3],cur[1][0],cur[1][1],cur[2][0],cur[2][1])); cur=None
            continue
        if cur and cur[0]==c: cur[2]=(x,y); cur[3]+=l
        else:
            if cur: print("   run",short(cur[0]),"%.1f mm from (%.1f,%.1f) to (%.1f,%.1f)"%(cur[3],cur[1][0],cur[1][1],cur[2][0],cur[2][1]))
            cur=[c,(x,y),(x,y),l]
    if cur: print("   run",short(cur[0]),"%.1f mm from (%.1f,%.1f) to (%.1f,%.1f)"%(cur[3],cur[1][0],cur[1][1],cur[2][0],cur[2][1]))
