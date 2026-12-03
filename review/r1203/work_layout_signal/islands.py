import sys; sys.path.insert(0,"review/r1203/work_layout_signal")
from lib import *
import math
def short(n): return n.encode('ascii','replace').decode().replace("?","")
# for each zone filled polygon (per layer, net) count same-net vias and through-hole/other-layer connections
conn=[]
for v in G["vias"]: conn.append((v["net"],Point(v["x"],v["y"]),"via",None))
for p in G["pads"]:
    for l,poly in p["polys"].items():
        conn.append((p["net"],Point(p["x"],p["y"]),"pad"+l,l))
print("layer net poly# area bbox  #vias  #pads(same layer) #tracks-touching")
rows=[]
for l in LAY:
    for z in G["layers"][l]["zones"]:
        for i,p in enumerate(z["polys"]):
            P=zpoly(p)
            if P.is_empty: continue
            nv=sum(1 for n,pt,k,ll in conn if n==z["net"] and k=="via" and P.buffer(0.05).contains(pt))
            npad=sum(1 for n,pt,k,ll in conn if n==z["net"] and k.startswith("pad") and ll==l and P.buffer(0.05).intersects(pt))
            # tracks of same net that touch
            nt=sum(1 for t in G["layers"][l]["tracks"] if t["net"]==z["net"] and P.buffer(0.05).intersects(LineString([(t["x1"],t["y1"]),(t["x2"],t["y2"])])))
            rows.append((l,short(z["net"]),i,P.area,P.bounds,nv,npad,nt))
for r in rows:
    l,n,i,a,b,nv,npad,nt=r
    flag=""
    if a<2000 and nv+npad<=1: flag="  <== few connections"
    if a>=0.5 and nv+npad+nt==0: flag="  <== ISOLATED"
    if a>=0.3 or flag: print("%-3s %-16s #%d area %8.1f bbox (%.1f,%.1f)-(%.1f,%.1f) vias %d pads %d trk %d%s"%(l,n,i,a,b[0],b[1],b[2],b[3],nv,npad,nt,flag))
