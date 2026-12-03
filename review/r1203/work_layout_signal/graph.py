import sys; sys.path.insert(0,"review/r1203/work_layout_signal")
from lib import *
import math, heapq
from collections import defaultdict
def key(l,x,y): return (l,round(x/0.05),round(y/0.05))
class NetGraph:
    def __init__(self,net):
        self.net=net
        self.adj=defaultdict(list)
        self.segs=[]
        for l in LAY:
            for t in G["layers"][l]["tracks"]:
                if t["net"]!=net: continue
                a=key(l,t["x1"],t["y1"]); b=key(l,t["x2"],t["y2"])
                d=math.hypot(t["x2"]-t["x1"],t["y2"]-t["y1"])
                self.adj[a].append((b,d)); self.adj[b].append((a,d)); self.segs.append((l,t))
        keys=list(self.adj.keys())
        # link same-layer endpoints that are within 0.12mm
        by={}
        for k in keys: by.setdefault(k[0],[]).append(k)
        for l,ks in by.items():
            for i in range(len(ks)):
                for j in range(i+1,len(ks)):
                    dd=math.hypot((ks[i][1]-ks[j][1])*0.05,(ks[i][2]-ks[j][2])*0.05)
                    if 0<dd<=0.13: self.adj[ks[i]].append((ks[j],dd)); self.adj[ks[j]].append((ks[i],dd))
        for v in G["vias"]:
            if v["net"]!=net: continue
            ex=[]
            for k in list(self.adj.keys()):
                if math.hypot(k[1]*0.05-v["x"],k[2]*0.05-v["y"])<=0.2: ex.append(k)
            for i in range(len(ex)):
                for j in range(i+1,len(ex)):
                    if ex[i][0]!=ex[j][0]: self.adj[ex[i]].append((ex[j],0)); self.adj[ex[j]].append((ex[i],0))
    def nearest(self,l,x,y):
        best=None
        for k in self.adj:
            if k[0]!=l: continue
            d=math.hypot(k[1]*0.05-x,k[2]*0.05-y)
            if best is None or d<best[0]: best=(d,k)
        return best
    def path(self,src,dst):
        dist={src:0}; prev={}; pq=[(0,src)]
        while pq:
            d,u=heapq.heappop(pq)
            if d>dist.get(u,1e9): continue
            if u==dst: break
            for v,w in self.adj[u]:
                if d+w<dist.get(v,1e9): dist[v]=d+w; prev[v]=u; heapq.heappush(pq,(d+w,v))
        if dst not in dist: return None,None
        p=[dst]
        while p[-1]!=src: p.append(prev[p[-1]])
        return dist[dst],p[::-1]
def padxy(ref,num,layer="F"):
    r=[(p["x"],p["y"]) for p in G["pads"] if p["ref"]==ref and p["num"]==str(num) and layer in p["layers"]]
    return r
def netlen_between(net,p1,p2,l1="F",l2="F"):
    g=NetGraph(net)
    a=g.nearest(l1,*p1); b=g.nearest(l2,*p2)
    if not a or not b: return None
    d,p=g.path(a[1],b[1])
    return d,a[0],b[0],p
