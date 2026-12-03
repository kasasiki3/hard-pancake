import sys; sys.path.insert(0,"review/r1203/work_layout_signal")
from lib import *
import math
from collections import defaultdict
L=defaultdict(lambda: defaultdict(float)); W=defaultdict(set); V=defaultdict(int)
for l in LAY:
    for t in G["layers"][l]["tracks"]:
        L[t["net"]][l]+=math.hypot(t["x2"]-t["x1"],t["y2"]-t["y1"]); W[t["net"]].add(t["w"])
for v in G["vias"]: V[v["net"]]+=1
def short(n): return n.encode('ascii','replace').decode().replace("??","").replace("?","")
rows=[]
for n in L:
    tot=sum(L[n].values())
    rows.append((n,tot))
for n,tot in sorted(rows,key=lambda r:r[0]):
    if n in("GND","VBUS","+3V3","+5V","GND_ISO") or n.startswith("Net-(J") and "Pin_1" in n: continue
    print("%-28s tot %6.1f F %5.1f B %5.1f vias %2d w %s"%(short(n),tot,L[n]["F"],L[n]["B"],V[n],sorted(W[n])))
