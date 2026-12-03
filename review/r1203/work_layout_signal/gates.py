import sys; sys.path.insert(0,"review/r1203/work_layout_signal")
from graph import *
import numpy as np
from shapely.geometry import LineString, MultiLineString
from shapely.ops import unary_union
def N(a): return a
def gnet(ref,num):
    for p in G["pads"]:
        if p["ref"]==ref and p["num"]==str(num): return p["net"]
def cen(ref,num,layer="F"):
    r=padxy(ref,num,layer); return r[0]
def pathpoly(net,p1,p2,l1="F",l2="F"):
    g=NetGraph(net)
    a=g.nearest(l1,*p1)[1]; b=g.nearest(l2,*p2)[1]
    d,p=g.path(a,b)
    if p is None: return None
    pts=[(k[0],k[1]*0.05,k[2]*0.05) for k in p]
    return d,pts
def sample(pts,step=0.5):
    out=[]
    for i in range(len(pts)-1):
        l,x1,y1=pts[i]; l2,x2,y2=pts[i+1]
        if l!=l2: continue
        L=math.hypot(x2-x1,y2-y1); n=max(1,int(L/step))
        for k in range(n+1): out.append((l,x1+(x2-x1)*k/n,y1+(y2-y1)*k/n))
    return out
phases={"A":dict(drv_gh=8,drv_sh=9,drv_gl=10,rgh="R44",rgl="R45",qh="Q1",ql="Q2",sh_via=(20.8,60.9)),
        "B":dict(drv_gh=17,drv_sh=16,drv_gl=15,rgh="R46",rgl="R47",qh="Q3",ql="Q4"),
        "C":dict(drv_gh=18,drv_sh=19,drv_gl=20,rgh="R48",rgl="R49",qh="Q5",ql="Q6")}
for ph,d in phases.items():
    print("== phase",ph)
    u=lambda n:cen("U2",n)
    ghnet=gnet("U2",d["drv_gh"]); shnet=gnet("U2",d["drv_sh"]); glnet=gnet("U2",d["drv_gl"])
    # GH: U2 pad -> R pad1
    r1=cen(d["rgh"],1); r2=cen(d["rgh"],2); gq=cen(d["qh"],4)
    a=pathpoly(ghnet,u(d["drv_gh"]),r1)
    gq_net=gnet(d["rgh"],2)
    b=pathpoly(gq_net,r2,gq)
    print(" GH U2->R:",None if not a else round(a[0],1)," R->Qgate:",None if not b else round(b[0],1))
    r1l=cen(d["rgl"],1); r2l=cen(d["rgl"],2); gql=cen(d["ql"],4)
    a2=pathpoly(glnet,u(d["drv_gl"]),r1l)
    gl_net=gnet(d["rgl"],2)
    b2=pathpoly(gl_net,r2l,gql)
    print(" GL U2->R:",None if not a2 else round(a2[0],1)," R->Qgate:",None if not b2 else round(b2[0],1))
    # SH: tracks of shnet narrow (<0.5)
    # find endpoint far from U2: use via list or longest path
    g=NetGraph(shnet)
    s=g.nearest("F",*u(d["drv_sh"]))[1]
    # farthest node
    dist={s:0};pq=[(0,s)]
    while pq:
        dd,uu=heapq.heappop(pq)
        if dd>dist[uu]: continue
        for v,w in g.adj[uu]:
            if dd+w<dist.get(v,1e9): dist[v]=dd+w; heapq.heappush(pq,(dd+w,v))
    far=max(dist,key=dist.get)
    print(" SH path length U2->tap:",round(dist[far],1),"tap at",far[0],far[1]*0.05,far[2]*0.05)
    dd,pp=g.path(s,far)
    shpts=[(k[0],k[1]*0.05,k[2]*0.05) for k in pp]
    # GH combined pts
    ghpts=(a[1] if a else [])+(b[1] if b else [])
    # separation along GH path to SH path (same layer, wherever)
    sh_lines={l:[] for l in LAY}
    for i in range(len(shpts)-1):
        if shpts[i][0]==shpts[i+1][0]: sh_lines[shpts[i][0]].append(LineString([shpts[i][1:],shpts[i+1][1:]]))
    shu={l:unary_union(v) for l,v in sh_lines.items() if v}
    seps=[]
    for l,x,y in sample(ghpts):
        if l in shu: seps.append((shu[l].distance(Point(x,y)),l,x,y))
    if seps:
        arr=np.array([s[0] for s in seps])
        print(" GH->SH separation (same layer) n=%d median %.2f max %.2f mm; samples with >2mm: %d"%(len(arr),np.median(arr),arr.max(),(arr>2).sum()))
    # also GL vs SP? done later
    for l in LAY:
        pass
