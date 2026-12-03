import sys; sys.path.insert(0,"review/r1203/work_layout_signal")
from graph import *
import numpy as np
from shapely.geometry import LineString, Polygon
def pn(ref,num): return [p["net"] for p in G["pads"] if p["ref"]==ref and p["num"]==str(num)][0]
def ctr(ref,num): return padxy(ref,num)[0]
def nearest_any(g,x,y):
    return min(g.adj.keys(), key=lambda k: math.hypot(k[1]*0.05-x,k[2]*0.05-y))
def pp(net,a,b):
    g=NetGraph(net); na=nearest_any(g,*a); nb=nearest_any(g,*b)
    d,p=g.path(na,nb)
    return d,[(k[1]*0.05,k[2]*0.05,k[0]) for k in p] if p else None
def fullpath(parts):
    pts=[]; L=0
    for d,p in parts: L+=d; pts+=p
    return L,pts
cfg={"A":dict(gh=8,sh=9,r="R44",q="Q1",tap=(20.8,60.9)),"B":dict(gh=17,sh=16,r="R46",q="Q3",tap=(43.98,60.0)),"C":dict(gh=18,sh=19,r="R48",q="Q5",tap=(57.6,60.9))}
for ph,c in cfg.items():
    ghn=pn("U2",c["gh"]); shn=pn("U2",c["sh"]); qg=pn(c["r"],2)
    a=pp(ghn,ctr("U2",c["gh"]),ctr(c["r"],1)); b=pp(qg,ctr(c["r"],2),ctr(c["q"],4))
    ghL,ghp=fullpath([a,b])
    sL,sp=pp(shn,ctr("U2",c["sh"]),c["tap"])
    P=Polygon([(x,y) for x,y,l in ghp]+[(x,y) for x,y,l in sp[::-1]])
    # sample separation XY
    S=LineString([(x,y) for x,y,l in sp])
    seps=[]
    for i in range(len(ghp)-1):
        x1,y1,_=ghp[i]; x2,y2,_=ghp[i+1]
        L=math.hypot(x2-x1,y2-y1); n=max(1,int(L/0.25))
        for k in range(n):
            x=x1+(x2-x1)*(k+.5)/n; y=y1+(y2-y1)*(k+.5)/n
            seps.append((S.distance(Point(x,y)),x,y,L/n))
    d=np.array([s[0] for s in seps]); w=np.array([s[3] for s in seps])
    far=[s for s in seps if s[0]>1.5]
    print("phase",ph,"GH path %.1f (U2->R %.1f, R->Q %.1f), SH path %.1f, enclosed area(buffer0) %.1f mm2, XY sep mean %.2f max %.2f, len>1.5mm %.1f"%(ghL,a[0],b[0],sL,P.buffer(0).area,(d*w).sum()/w.sum(),d.max(),w[d>1.5].sum()))
    if far: print("   far region x %.1f..%.1f y %.1f..%.1f"%(min(f[1] for f in far),max(f[1] for f in far),min(f[2] for f in far),max(f[2] for f in far)))
