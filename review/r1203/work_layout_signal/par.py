import sys; sys.path.insert(0,"review/r1203/work_layout_signal")
from lib import *
import math
def short(n): return n.encode('ascii','replace').decode().replace("?","")
def tg(net,l):
    gs=[LineString([(t["x1"],t["y1"]),(t["x2"],t["y2"])]) for t in G["layers"][l]["tracks"] if t["net"]==net]
    return unary_union(gs) if gs else None
allnets={l:{} for l in LAY}
for l in ("F","B"):
    for t in G["layers"][l]["tracks"]:
        allnets[l].setdefault(t["net"],[]).append(LineString([(t["x1"],t["y1"]),(t["x2"],t["y2"])]).buffer(t["w"]/2))
allnets={l:{n:unary_union(v) for n,v in d.items()} for l,d in allnets.items()}
def parallel(net,dist=0.5,minlen=1.0):
    out=[]
    for l in ("F","B"):
        c=tg(net,l)
        if c is None: continue
        for n,g in allnets[l].items():
            if n==net: continue
            inter=c.intersection(g.buffer(dist))
            L=inter.length
            if L>=minlen: out.append((round(L,1),l,short(n)))
    return sorted(out,reverse=True)
if __name__=="__main__":
    for n in sys.argv[1:]:
        print(short(n),parallel(n)[:8])
